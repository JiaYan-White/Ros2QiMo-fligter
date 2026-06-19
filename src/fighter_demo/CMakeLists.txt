cmake_minimum_required(VERSION 3.8)
project(fighter_demo)

find_package(ament_cmake REQUIRED)
find_package(ament_cmake_python REQUIRED)

ament_python_install_package(${PROJECT_NAME})

install(PROGRAMS
  scripts/gazebo_controller
  scripts/keyboard_control
  DESTINATION lib/${PROJECT_NAME}
)

install(DIRECTORY
  launch
  meshes
  models
  worlds
  DESTINATION share/${PROJECT_NAME}
)

ament_package()
