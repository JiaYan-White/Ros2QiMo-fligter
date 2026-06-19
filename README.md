# ROS2 + Gazebo 战斗机移动与投掷演示项目说明

## 1. 项目名称

基于 ROS2 Jazzy 与 Gazebo Sim 的战斗机移动及武器投掷仿真演示系统。

## 2. 项目目标

本项目的目标是在 ROS2 工作空间中实现一个简单的战斗机仿真演示：

- 在 Gazebo 中显示一个具有战斗机外形的模型。
- 通过 ROS2 话题控制飞机移动。
- 通过 ROS2 服务触发武器投掷。
- 支持自动演示模式，可以一键完成飞行、转向和连续投掷。
- 支持 `/fighter/state` 状态话题，便于答辩时展示飞机位置、航向和武器状态。
- 不考虑真实空气动力学、发动机推力、碰撞破坏等复杂物理效果。
- 重点展示 ROS2 节点通信、Gazebo 场景建模、模型位姿控制和仿真流程设计。

该项目适合作为期末答辩演示项目，重点不是高精度飞行动力学，而是完整展示一个 ROS2 + Gazebo 仿真系统从建模、控制到运行演示的基本流程。

## 3. 技术路线

项目采用的主要技术如下：

1. ROS2 Jazzy

   ROS2 作为系统的通信与控制框架，负责节点运行、话题发布、服务调用和 launch 启动管理。

2. Gazebo Sim

   Gazebo 用于三维仿真场景显示。项目中飞机和武器模型都在 Gazebo 世界文件中定义。

3. SDF 模型文件

   SDF 是 Gazebo 常用的场景和模型描述格式。本项目使用 SDF 描述地面、光照、飞机模型和武器模型。

4. ROS2 Topic

   使用 `/fighter/cmd_vel` 话题接收飞机控制指令。消息类型为：

   ```bash
   geometry_msgs/msg/Twist
   ```

5. ROS2 Service

   使用 `/fighter/drop_weapon` 服务触发武器投掷。服务类型为：

   ```bash
   std_srvs/srv/Trigger
   ```

6. Gazebo 实体状态设置接口

   控制节点通过 `ros_gz_sim` 提供的实体状态服务直接设置模型位置和姿态：

   ```bash
   /gzserver/set_entity_state
   ```

   这种方式绕过了复杂物理引擎，符合本项目“不考虑真实物理，只实现移动和投掷效果”的需求。

7. 状态话题

   控制节点发布 `/fighter/state`，内容为 JSON 字符串，包括当前模式、飞机位置、高度、航向、可用武器数量和落地效果状态。

## 4. 系统结构

项目位于：

```bash
/home/bai/ros2_ws/src/fighter_demo
```

主要文件结构如下：

```bash
fighter_demo/
├── CMakeLists.txt
├── package.xml
├── README.md
├── fighter_demo/
│   ├── __init__.py
│   ├── gazebo_controller.py
│   └── keyboard_control.py
├── launch/
│   └── fighter_demo.launch.py
├── meshes/
│   └── fighter_jet.obj
├── models/
│   ├── fighter/
│   ├── weapon/
│   └── impact/
├── scripts/
│   ├── gazebo_controller
│   └── keyboard_control
└── worlds/
    └── fighter_world.sdf
```

各部分功能说明：

- `fighter_world.sdf`

  定义 Gazebo 世界，包括地面、跑道、光照、战斗机、武器和落地效果实体。

- `meshes/fighter_jet.obj`

  自定义战斗机三角网格模型，替代最初的圆柱体拼装外形。

- `models/fighter` / `models/weapon` / `models/impact`

  分别定义战斗机模型、武器模型和武器落地闪光效果模型。

- `gazebo_controller.py`

  核心控制节点。它接收速度指令，更新飞机位置，处理武器投掷、自动演示、状态发布和落地效果。

- `keyboard_control.py`

  键盘控制节点。用于通过键盘发布 `/fighter/cmd_vel`，并调用 `/fighter/drop_weapon` 服务。

- `fighter_demo.launch.py`

  一键启动 Gazebo server、Gazebo GUI 和控制节点。

- `package.xml` / `CMakeLists.txt`

  ROS2 包配置文件，声明依赖、安装 Python 节点、安装 launch 文件和 world 文件。

## 5. 核心实现原理

### 5.1 飞机移动原理

飞机的位置由控制节点内部维护，主要变量包括：

```python
self.x
self.y
self.z
self.yaw
```

当节点收到 `/fighter/cmd_vel` 上的 `Twist` 消息后，会根据线速度和角速度更新飞机的位置：

- `linear.x` 控制前进和后退。
- `linear.y` 控制左右平移。
- `linear.z` 控制上升和下降。
- `angular.z` 控制左右转向。

更新后的位姿通过 Gazebo ROS 接口 `/gzserver/set_entity_state` 发送给 Gazebo，使飞机模型在仿真界面中移动。

### 5.2 武器投掷原理

系统中预置 4 枚武器模型。武器一开始被隐藏在地下：

```bash
z = -50
```

当调用 `/fighter/drop_weapon` 服务后，控制节点会把武器移动到飞机下方，然后每一帧更新它的位置：

- 水平方向：沿飞机当前朝向向前运动。
- 垂直方向：固定速度向下运动。
- 落到地面高度后，武器再次被移动到地下隐藏。
- 同时激活一个 `impact` 模型，在落点位置短暂显示红橙色闪光效果。

该设计不模拟真实弹道，只展示“从飞机释放武器并向下运动”的可视化效果。

### 5.3 自动演示模式

控制节点提供 `/fighter/start_demo` 服务。调用后，系统会自动执行一段预设动作：

- 起始飞行并爬升。
- 向前飞行。
- 左右转向。
- 在多个时间点连续投掷武器。
- 自动停止并回到手动控制模式。

自动演示适合答辩现场使用，可以减少手动操作失误。

### 5.4 为什么不使用真实物理引擎

本项目的目标是完成一个可演示的 ROS2 + Gazebo 控制流程，而不是实现真实战斗机动力学。

如果使用真实物理，需要考虑：

- 机翼升力
- 空气阻力
- 发动机推力
- 姿态稳定
- 重力和碰撞
- 控制器参数调节

这些内容会显著增加项目复杂度，不适合当前演示目标。因此本项目采用“直接设置模型位姿”的方式，使系统更稳定、逻辑更清晰、答辩演示更容易控制。

## 6. 安装依赖

本项目需要 ROS2 Jazzy 和 Gazebo Sim 的 ROS2 集成包。

如果系统还没有安装 Gazebo 相关依赖，需要执行：

```bash
sudo apt install ros-jazzy-ros-gz
```

检查 ROS2 版本：

```bash
echo $ROS_DISTRO
```

正常情况下应输出：

```bash
jazzy
```

## 7. 编译方法

进入 ROS2 工作空间：

```bash
cd ~/ros2_ws
```

编译本项目：

```bash
colcon build --packages-select fighter_demo --cmake-args -DPython3_EXECUTABLE=/usr/bin/python3
```

加载工作空间环境：

```bash
source install/setup.bash
```

说明：

这里显式指定 `/usr/bin/python3`，是为了避免系统中其他 Python 版本影响 ROS2 构建。

## 8. 启动方法

### 8.1 启动 Gazebo 和控制节点

打开第一个终端：

```bash
cd ~/ros2_ws
source install/setup.bash
ros2 launch fighter_demo fighter_demo.launch.py
```

启动后应出现 Gazebo 界面，并显示地面、战斗机模型和仿真场景。

### 8.2 启动键盘控制

打开第二个终端：

```bash
cd ~/ros2_ws
source install/setup.bash
ros2 run fighter_demo keyboard_control
```

键盘控制方式：

```bash
w      前进
s      后退
a      左转
d      右转
q      向左平移
e      向右平移
r      上升
f      下降
space  停止
x      投掷武器
p      启动自动演示
o      停止自动演示
```

### 8.3 使用服务命令投掷武器

除了键盘按 `x`，也可以直接调用 ROS2 服务：

```bash
ros2 service call /fighter/drop_weapon std_srvs/srv/Trigger {}
```

### 8.4 自动演示和状态查看

启动自动演示：

```bash
ros2 service call /fighter/start_demo std_srvs/srv/Trigger {}
```

停止自动演示：

```bash
ros2 service call /fighter/stop_demo std_srvs/srv/Trigger {}
```

查看状态话题：

```bash
ros2 topic echo /fighter/state
```

## 9. 演示流程建议

答辩演示时可以按以下顺序进行：

1. 介绍项目目标

   本项目实现了一个基于 ROS2 和 Gazebo 的战斗机仿真演示，可以控制飞机移动，并模拟武器投掷。

2. 展示项目目录结构

   重点说明 `worlds`、`launch`、`fighter_demo` 三个目录的作用。

3. 展示 Gazebo 世界文件

   打开：

   ```bash
   ~/ros2_ws/src/fighter_demo/worlds/fighter_world.sdf
   ```

   说明飞机模型使用自定义 OBJ mesh，外形包含尖鼻、扁平机身、后掠翼、双垂尾、座舱和尾喷口。

4. 展示控制节点

   打开：

   ```bash
   ~/ros2_ws/src/fighter_demo/fighter_demo/gazebo_controller.py
   ```

   说明该节点负责接收速度指令、更新飞机状态、处理武器投掷服务。

5. 启动仿真

   执行：

   ```bash
   ros2 launch fighter_demo fighter_demo.launch.py
   ```

6. 启动键盘控制

   执行：

   ```bash
   ros2 run fighter_demo keyboard_control
   ```

7. 演示飞机移动

   使用 `w`、`a`、`d`、`r`、`f` 等按键展示飞机前进、转向、上升和下降。

8. 演示武器投掷

   按 `x`，观察武器从飞机下方释放并向下移动。武器落地后会出现短暂闪光效果。

9. 演示自动模式

   调用：

   ```bash
   ros2 service call /fighter/start_demo std_srvs/srv/Trigger {}
   ```

   或在键盘控制终端按 `p`，展示自动飞行和连续投掷。

10. 总结项目特点

   强调本项目完成了 ROS2 通信、Gazebo 建模、模型控制、自动演示、状态发布和服务触发动作的完整流程。

## 10. 答辩可讲解重点

可以重点讲以下内容：

1. 为什么选择 ROS2

   ROS2 提供了标准的话题、服务和 launch 机制，适合搭建机器人和仿真系统。

2. 为什么选择 Gazebo

   Gazebo 可以提供三维仿真环境，适合展示模型运动和交互效果。

3. 为什么采用 SDF 建模

   SDF 是 Gazebo 原生支持的格式，可以直接描述世界、模型、光照和几何体。

4. 为什么直接设置位姿

   本项目目标是演示移动和投掷效果，不需要真实飞行动力学。直接设置位姿可以降低复杂度，提高演示稳定性。

5. ROS2 通信机制如何体现

   - `/fighter/cmd_vel` 体现 topic 通信。
   - `/fighter/drop_weapon` 体现 service 通信。
   - `/fighter/start_demo` 和 `/fighter/stop_demo` 体现服务触发自动流程。
   - `/fighter/state` 体现状态发布与调试输出。
   - launch 文件体现 ROS2 多节点启动管理。

6. 项目可扩展方向

   后续可以继续增加：

   - 更真实的飞机材质和贴图
   - 摄像头视角
   - 更多自动飞行路径
   - 简单碰撞检测
   - 真实动力学和 PID 控制

## 11. 常见问题

### 11.1 启动时报找不到 ros_gz_interfaces

说明 Gazebo ROS 集成包没有安装，需要执行：

```bash
sudo apt install ros-jazzy-ros-gz
```

### 11.2 ros2 找不到 fighter_demo 包

说明没有 source 工作空间：

```bash
cd ~/ros2_ws
source install/setup.bash
```

然后再检查：

```bash
ros2 pkg prefix fighter_demo
```

### 11.3 colcon build 出现 Python 版本问题

使用下面的命令重新编译：

```bash
cd ~/ros2_ws
colcon build --packages-select fighter_demo --cmake-clean-cache --cmake-args -DPython3_EXECUTABLE=/usr/bin/python3
```

## 12. 总结

本项目完成了一个基于 ROS2 Jazzy 和 Gazebo Sim 的战斗机移动及武器投掷仿真系统。

系统通过 Gazebo 显示三维场景，通过 ROS2 topic 控制飞机移动，通过 ROS2 service 触发武器投掷和自动演示，并通过 `/fighter/state` 发布运行状态。虽然没有使用真实飞行动力学，但项目完整体现了 ROS2 与 Gazebo 联合仿真的基本开发流程，适合作为课程期末答辩中的仿真演示项目。
