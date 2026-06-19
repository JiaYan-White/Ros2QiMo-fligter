import select
import sys
import termios
import tty

import rclpy
from geometry_msgs.msg import Twist
from rclpy.node import Node
from std_srvs.srv import Trigger


HELP = """
Keyboard control:
  w/s: set forward/back
  a/d: set yaw left/right
  q/e: set strafe left/right
  r/f: set up/down
  space: stop all motion
  x: drop weapon
  p: start auto demo
  o: stop auto demo
  Ctrl-C: quit
"""


class KeyboardControl(Node):
    def __init__(self):
        super().__init__('fighter_keyboard_control')
        self.pub = self.create_publisher(Twist, 'fighter/cmd_vel', 10)
        self.drop_client = self.create_client(Trigger, 'fighter/drop_weapon')
        self.demo_start_client = self.create_client(Trigger, 'fighter/start_demo')
        self.demo_stop_client = self.create_client(Trigger, 'fighter/stop_demo')
        self.twist = Twist()
        self.timer = self.create_timer(0.05, self.publish_twist)

    def publish_twist(self):
        self.pub.publish(self.twist)

    def set_key(self, key):
        if key == 'w':
            self.twist.linear.x = 3.0
        elif key == 's':
            self.twist.linear.x = -1.5
        elif key == 'q':
            self.twist.linear.y = 1.5
        elif key == 'e':
            self.twist.linear.y = -1.5
        elif key == 'r':
            self.twist.linear.z = 1.5
        elif key == 'f':
            self.twist.linear.z = -1.5
        elif key == 'a':
            self.twist.angular.z = 1.4
        elif key == 'd':
            self.twist.angular.z = -1.4
        elif key == ' ':
            self.twist = Twist()
        elif key == 'x':
            self.call_trigger(self.drop_client, 'drop')
            return
        elif key == 'p':
            self.call_trigger(self.demo_start_client, 'start demo')
            return
        elif key == 'o':
            self.call_trigger(self.demo_stop_client, 'stop demo')
            return
        else:
            return

        self.publish_twist()
        print(
            'cmd: '
            f'linear=({self.twist.linear.x:.1f}, {self.twist.linear.y:.1f}, {self.twist.linear.z:.1f}) '
            f'angular_z={self.twist.angular.z:.1f}',
            flush=True,
        )

    def call_trigger(self, client, label):
        if not client.service_is_ready():
            client.wait_for_service(timeout_sec=0.2)
        if client.service_is_ready():
            future = client.call_async(Trigger.Request())
            future.add_done_callback(lambda future: self.on_trigger_response(future, label))
        else:
            print(f'{label}: service not ready', flush=True)

    def on_trigger_response(self, future, label):
        try:
            result = future.result()
            print(f'{label}: {result.message}', flush=True)
        except Exception as exc:
            self.get_logger().warning(f'{label} request failed: {exc}')


def read_key(settings):
    tty.setraw(sys.stdin.fileno())
    readable, _, _ = select.select([sys.stdin], [], [], 0.05)
    key = sys.stdin.read(1) if readable else ''
    termios.tcsetattr(sys.stdin, termios.TCSADRAIN, settings)
    return key


def main(args=None):
    if not sys.stdin.isatty():
        print(
            'keyboard_control must be run in an interactive terminal. '
            'Open a normal terminal and run: ros2 run fighter_demo keyboard_control',
            file=sys.stderr,
            flush=True,
        )
        return 1

    rclpy.init(args=args)
    node = KeyboardControl()
    settings = termios.tcgetattr(sys.stdin)
    print(HELP)

    pressed_key = ''
    try:
        while rclpy.ok():
            key = read_key(settings)
            if key == '\x03':
                break
            if key:
                pressed_key = key
                node.set_key(key)
            rclpy.spin_once(node, timeout_sec=0.0)
    finally:
        node.twist = Twist()
        node.pub.publish(node.twist)
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, settings)
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
