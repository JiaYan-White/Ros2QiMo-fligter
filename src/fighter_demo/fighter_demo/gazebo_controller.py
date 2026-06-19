import json
import math
from dataclasses import dataclass

import rclpy
from geometry_msgs.msg import Pose, Twist
from rclpy.node import Node
from simulation_interfaces.msg import Result
from simulation_interfaces.srv import SetEntityState
from std_msgs.msg import String
from std_srvs.srv import Trigger


@dataclass
class WeaponState:
    name: str
    active: bool = False
    x: float = 0.0
    y: float = 0.0
    z: float = -50.0
    yaw: float = 0.0
    age: float = 0.0
    needs_pose_update: bool = True


@dataclass
class ImpactState:
    name: str
    active: bool = False
    x: float = 0.0
    y: float = 0.0
    z: float = -50.0
    age: float = 0.0
    needs_pose_update: bool = True


class GazeboFighterController(Node):
    def __init__(self):
        super().__init__('fighter_gazebo_controller')

        self.declare_parameter('pose_service', '/gzserver/set_entity_state')
        self.declare_parameter('fighter_name', 'fighter')
        self.declare_parameter('weapon_names', ['weapon_0', 'weapon_1', 'weapon_2', 'weapon_3'])
        self.declare_parameter('impact_names', ['impact_0', 'impact_1'])
        self.declare_parameter('update_hz', 30.0)
        self.declare_parameter('linear_speed_scale', 1.0)
        self.declare_parameter('angular_speed_scale', 1.0)
        self.declare_parameter('weapon_forward_speed', 4.0)
        self.declare_parameter('weapon_drop_speed', 3.0)
        self.declare_parameter('weapon_ground_z', 0.18)
        self.declare_parameter('weapon_hidden_z', -50.0)
        self.declare_parameter('weapon_lifetime', 7.0)
        self.declare_parameter('impact_lifetime', 1.2)
        self.declare_parameter('state_publish_hz', 5.0)
        self.declare_parameter('pose_publish_hz', 15.0)
        self.declare_parameter('max_pending_pose_requests', 25)

        self.pose_service = self.get_parameter('pose_service').value
        self.fighter_name = self.get_parameter('fighter_name').value
        self.linear_speed_scale = self.get_parameter('linear_speed_scale').value
        self.angular_speed_scale = self.get_parameter('angular_speed_scale').value
        self.weapon_forward_speed = self.get_parameter('weapon_forward_speed').value
        self.weapon_drop_speed = self.get_parameter('weapon_drop_speed').value
        self.weapon_ground_z = self.get_parameter('weapon_ground_z').value
        self.weapon_hidden_z = self.get_parameter('weapon_hidden_z').value
        self.weapon_lifetime = self.get_parameter('weapon_lifetime').value
        self.impact_lifetime = self.get_parameter('impact_lifetime').value

        self.x = 0.0
        self.y = 0.0
        self.z = 4.0
        self.yaw = 0.0
        self.roll = 0.0
        self.pitch = 0.0
        self.cmd = Twist()
        self.pending_futures = []
        self.service_ready_logged = False
        self.pose_publish_elapsed = 0.0
        self.pose_publish_period = 1.0 / float(self.get_parameter('pose_publish_hz').value)
        self.max_pending_pose_requests = int(self.get_parameter('max_pending_pose_requests').value)
        self.demo_active = False
        self.demo_time = 0.0
        self.demo_drops_done: set[float] = set()

        weapon_names = list(self.get_parameter('weapon_names').value)
        self.weapons = [WeaponState(name=name, z=self.weapon_hidden_z) for name in weapon_names]
        impact_names = list(self.get_parameter('impact_names').value)
        self.impacts = [ImpactState(name=name, z=self.weapon_hidden_z) for name in impact_names]
        self.wait_log_time = 0.0
        self.state_publish_period = 1.0 / float(self.get_parameter('state_publish_hz').value)
        self.state_publish_elapsed = 0.0

        self.pose_client = self.create_client(SetEntityState, self.pose_service)
        self.state_pub = self.create_publisher(String, 'fighter/state', 10)
        self.cmd_sub = self.create_subscription(Twist, 'fighter/cmd_vel', self.on_cmd_vel, 10)
        self.drop_srv = self.create_service(Trigger, 'fighter/drop_weapon', self.on_drop_weapon)
        self.demo_start_srv = self.create_service(Trigger, 'fighter/start_demo', self.on_start_demo)
        self.demo_stop_srv = self.create_service(Trigger, 'fighter/stop_demo', self.on_stop_demo)

        update_hz = float(self.get_parameter('update_hz').value)
        self.dt = 1.0 / update_hz
        self.timer = self.create_timer(self.dt, self.on_timer)

        self.get_logger().info(
            f'Gazebo fighter controller started. Waiting for {self.pose_service}. '
            'Publish Twist to /fighter/cmd_vel and call /fighter/drop_weapon.'
        )

    def on_cmd_vel(self, msg: Twist):
        if not self.demo_active:
            self.cmd = msg

    def on_drop_weapon(self, request, response):
        del request
        success, message = self.drop_weapon()
        response.success = success
        response.message = message
        return response

    def on_start_demo(self, request, response):
        del request
        self.reset_scene()
        self.demo_active = True
        self.demo_time = 0.0
        self.demo_drops_done.clear()
        response.success = True
        response.message = 'demo started'
        return response

    def on_stop_demo(self, request, response):
        del request
        self.demo_active = False
        self.cmd = Twist()
        response.success = True
        response.message = 'demo stopped'
        return response

    def drop_weapon(self):
        weapon = self.next_free_weapon()
        if weapon is None:
            return False, 'no free weapon slot'

        weapon.active = True
        weapon.x = self.x + math.cos(self.yaw) * 0.35
        weapon.y = self.y + math.sin(self.yaw) * 0.35
        weapon.z = max(self.z - 0.45, self.weapon_ground_z)
        weapon.yaw = self.yaw
        weapon.age = 0.0

        return True, f'dropped {weapon.name}'

    def next_free_weapon(self):
        for weapon in self.weapons:
            if not weapon.active:
                return weapon
        return None

    def next_free_impact(self):
        for impact in self.impacts:
            if not impact.active:
                return impact
        return self.impacts[0] if self.impacts else None

    def on_timer(self):
        if not self.pose_client.service_is_ready():
            self.pose_client.wait_for_service(timeout_sec=0.0)
            now = self.get_clock().now().nanoseconds * 1e-9
            if now - self.wait_log_time > 2.0:
                self.get_logger().warning(
                    f'waiting for Gazebo pose service: {self.pose_service}'
                )
                self.wait_log_time = now
            return

        if not self.service_ready_logged:
            self.get_logger().info(f'connected to Gazebo pose service: {self.pose_service}')
            self.service_ready_logged = True

        self.prune_futures()
        if self.demo_active:
            self.update_demo()
        self.update_fighter()
        self.update_weapons()
        self.update_impacts()
        self.publish_entity_poses_if_due()
        self.publish_state_if_due()

    def update_demo(self):
        self.demo_time += self.dt
        cmd = Twist()

        if self.demo_time < 2.5:
            cmd.linear.x = 2.5
            cmd.linear.z = 0.8
        elif self.demo_time < 6.0:
            cmd.linear.x = 3.6
        elif self.demo_time < 10.0:
            cmd.linear.x = 3.2
            cmd.angular.z = 0.55
        elif self.demo_time < 13.5:
            cmd.linear.x = 3.0
            cmd.angular.z = -0.45
            cmd.linear.z = -0.25
        elif self.demo_time < 16.5:
            cmd.linear.x = 2.4
            cmd.linear.z = 0.35
        elif self.demo_time < 18.0:
            cmd.linear.x = 1.0
        else:
            self.demo_active = False
            cmd = Twist()
            self.get_logger().info('demo finished')

        for drop_time in (4.0, 8.0, 12.0, 15.0):
            if self.demo_time >= drop_time and drop_time not in self.demo_drops_done:
                self.drop_weapon()
                self.demo_drops_done.add(drop_time)

        self.cmd = cmd

    def update_fighter(self):
        forward = self.cmd.linear.x * self.linear_speed_scale
        lateral = self.cmd.linear.y * self.linear_speed_scale
        vertical = self.cmd.linear.z * self.linear_speed_scale
        yaw_rate = self.cmd.angular.z * self.angular_speed_scale

        cos_yaw = math.cos(self.yaw)
        sin_yaw = math.sin(self.yaw)
        self.x += (forward * cos_yaw - lateral * sin_yaw) * self.dt
        self.y += (forward * sin_yaw + lateral * cos_yaw) * self.dt
        self.z = max(0.8, self.z + vertical * self.dt)
        self.yaw = normalize_angle(self.yaw + yaw_rate * self.dt)

        self.roll = clamp(-yaw_rate * 0.35, -0.65, 0.65)
        self.pitch = clamp(vertical * 0.08, -0.35, 0.35)

    def update_weapons(self):
        for weapon in self.weapons:
            if not weapon.active:
                weapon.z = self.weapon_hidden_z
                continue

            weapon.x += math.cos(weapon.yaw) * self.weapon_forward_speed * self.dt
            weapon.y += math.sin(weapon.yaw) * self.weapon_forward_speed * self.dt
            weapon.z -= self.weapon_drop_speed * self.dt
            weapon.age += self.dt

            if weapon.z <= self.weapon_ground_z or weapon.age >= self.weapon_lifetime:
                if weapon.z <= self.weapon_ground_z:
                    self.activate_impact(weapon.x, weapon.y)
                weapon.active = False
                weapon.z = self.weapon_hidden_z
                weapon.needs_pose_update = True

    def update_impacts(self):
        for impact in self.impacts:
            if not impact.active:
                impact.z = self.weapon_hidden_z
                continue
            impact.age += self.dt
            if impact.age >= self.impact_lifetime:
                impact.active = False
                impact.z = self.weapon_hidden_z
                impact.needs_pose_update = True

    def activate_impact(self, x, y):
        impact = self.next_free_impact()
        if impact is None:
            return
        impact.active = True
        impact.x = x
        impact.y = y
        impact.z = self.weapon_ground_z + 0.45
        impact.age = 0.0
        impact.needs_pose_update = True

    def reset_scene(self):
        self.x = 0.0
        self.y = 0.0
        self.z = 4.0
        self.yaw = 0.0
        self.roll = 0.0
        self.pitch = 0.0
        self.cmd = Twist()
        for weapon in self.weapons:
            weapon.active = False
            weapon.x = 0.0
            weapon.y = 0.0
            weapon.z = self.weapon_hidden_z
            weapon.yaw = 0.0
            weapon.age = 0.0
            weapon.needs_pose_update = True
        for impact in self.impacts:
            impact.active = False
            impact.x = 0.0
            impact.y = 0.0
            impact.z = self.weapon_hidden_z
            impact.age = 0.0
            impact.needs_pose_update = True

    def publish_entity_poses_if_due(self):
        self.pose_publish_elapsed += self.dt
        if self.pose_publish_elapsed < self.pose_publish_period:
            return
        self.pose_publish_elapsed = 0.0

        if len(self.pending_futures) > self.max_pending_pose_requests:
            return

        self.set_entity_pose(self.fighter_name, self.x, self.y, self.z, self.roll, self.pitch, self.yaw)
        for weapon in self.weapons:
            if weapon.active or weapon.needs_pose_update:
                self.set_entity_pose(weapon.name, weapon.x, weapon.y, weapon.z, 0.0, 0.0, weapon.yaw)
                weapon.needs_pose_update = False
        for impact in self.impacts:
            if impact.active or impact.needs_pose_update:
                self.set_entity_pose(impact.name, impact.x, impact.y, impact.z, 0.0, 0.0, 0.0)
                impact.needs_pose_update = False

    def set_entity_pose(self, name, x, y, z, roll, pitch, yaw):
        request = SetEntityState.Request()
        request.entity = name
        request.state.header.frame_id = ''
        request.state.pose = make_pose(x, y, z, roll, pitch, yaw)
        self.pending_futures.append(self.pose_client.call_async(request))

    def prune_futures(self):
        kept = []
        for future in self.pending_futures:
            if future.done():
                try:
                    result = future.result()
                    if result is not None and result.result.result != Result.RESULT_OK:
                        self.get_logger().debug(
                            'Gazebo rejected a set_entity_state request: '
                            f'{result.result.error_message}'
                        )
                except Exception as exc:
                    self.get_logger().debug(f'set_entity_state request failed: {exc}')
            else:
                kept.append(future)
        self.pending_futures = kept[-100:]

    def publish_state_if_due(self):
        self.state_publish_elapsed += self.dt
        if self.state_publish_elapsed < self.state_publish_period:
            return
        self.state_publish_elapsed = 0.0

        msg = String()
        msg.data = json.dumps(
            {
                'mode': 'demo' if self.demo_active else 'manual',
                'position': {
                    'x': round(self.x, 2),
                    'y': round(self.y, 2),
                    'z': round(self.z, 2),
                },
                'yaw_deg': round(math.degrees(self.yaw), 1),
                'active_weapons': sum(1 for weapon in self.weapons if weapon.active),
                'free_weapons': sum(1 for weapon in self.weapons if not weapon.active),
                'active_impacts': sum(1 for impact in self.impacts if impact.active),
            },
            separators=(',', ':'),
        )
        self.state_pub.publish(msg)


def make_pose(x, y, z, roll, pitch, yaw):
    pose = Pose()
    pose.position.x = x
    pose.position.y = y
    pose.position.z = z
    pose.orientation = quaternion_from_euler(roll, pitch, yaw)
    return pose


def quaternion_from_euler(roll, pitch, yaw):
    cy = math.cos(yaw * 0.5)
    sy = math.sin(yaw * 0.5)
    cp = math.cos(pitch * 0.5)
    sp = math.sin(pitch * 0.5)
    cr = math.cos(roll * 0.5)
    sr = math.sin(roll * 0.5)

    from geometry_msgs.msg import Quaternion

    q = Quaternion()
    q.w = cr * cp * cy + sr * sp * sy
    q.x = sr * cp * cy - cr * sp * sy
    q.y = cr * sp * cy + sr * cp * sy
    q.z = cr * cp * sy - sr * sp * cy
    return q


def clamp(value, lower, upper):
    return max(lower, min(upper, value))


def normalize_angle(angle):
    return math.atan2(math.sin(angle), math.cos(angle))


def main(args=None):
    rclpy.init(args=args)
    node = GazeboFighterController()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
