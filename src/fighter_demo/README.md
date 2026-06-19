# fighter_demo

Simple ROS 2 Jazzy + Gazebo Sim demo:

- A fighter-style aircraft model is displayed in Gazebo.
- The aircraft is moved by publishing `geometry_msgs/msg/Twist` to `/fighter/cmd_vel`.
- Four weapon models can be dropped with the `/fighter/drop_weapon` service.
- `/fighter/start_demo` runs an automatic flight and weapon-drop sequence.
- `/fighter/state` publishes a compact JSON status string for presentation and debugging.
- The demo intentionally sets entity states directly instead of using real flight physics.

## Dependencies

Install Gazebo Sim integration for ROS 2 Jazzy if it is not already installed:

```bash
sudo apt install ros-jazzy-ros-gz
```

## Build

From the workspace root:

```bash
cd ~/ros2_ws
colcon build --packages-select fighter_demo --cmake-args -DPython3_EXECUTABLE=/usr/bin/python3
source install/setup.bash
```

The explicit `Python3_EXECUTABLE` argument avoids using a non-ROS Python interpreter if one is cached in CMake.

## Run

Start Gazebo and the fighter controller:

```bash
ros2 launch fighter_demo fighter_demo.launch.py
```

In another terminal:

```bash
cd ~/ros2_ws
source install/setup.bash
ros2 run fighter_demo keyboard_control
```

Keyboard controls:

- `w` / `s`: forward / backward
- `a` / `d`: yaw left / right
- `q` / `e`: strafe left / right
- `r` / `f`: up / down
- `space`: stop
- `x`: drop weapon
- `p`: start automatic demo
- `o`: stop automatic demo

You can also drop with a service call:

```bash
ros2 service call /fighter/drop_weapon std_srvs/srv/Trigger {}
```

Start or stop the automatic demo:

```bash
ros2 service call /fighter/start_demo std_srvs/srv/Trigger {}
ros2 service call /fighter/stop_demo std_srvs/srv/Trigger {}
```

Watch the controller state:

```bash
ros2 topic echo /fighter/state
```
