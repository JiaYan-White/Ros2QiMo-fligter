import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    pkg_share = get_package_share_directory('fighter_demo')
    world_path = os.path.join(pkg_share, 'worlds', 'fighter_world.sdf')
    gz_server_launch = PythonLaunchDescriptionSource([
        FindPackageShare('ros_gz_sim'), '/launch/gz_server.launch.py'
    ])

    return LaunchDescription([
        DeclareLaunchArgument(
            'gui',
            default_value='true',
            description='Start the Gazebo graphical client.',
        ),
        DeclareLaunchArgument(
            'pose_service',
            default_value='/gzserver/set_entity_state',
            description='Gazebo ROS set-entity-state service used by the fighter controller.',
        ),
        IncludeLaunchDescription(
            gz_server_launch,
            launch_arguments={
                'world_sdf_file': world_path,
                'verbosity_level': '3',
            }.items(),
        ),
        ExecuteProcess(
            cmd=['gz', 'sim', '-g'],
            output='screen',
            condition=IfCondition(LaunchConfiguration('gui')),
        ),
        Node(
            package='fighter_demo',
            executable='gazebo_controller',
            name='fighter_gazebo_controller',
            output='screen',
            parameters=[{
                'pose_service': LaunchConfiguration('pose_service'),
                'fighter_name': 'fighter',
                'weapon_names': ['weapon_0', 'weapon_1', 'weapon_2', 'weapon_3'],
                'impact_names': ['impact_0', 'impact_1'],
            }],
        ),
    ])
