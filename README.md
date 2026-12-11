# UR + Robotiq ROS 2


## 1. Setup

The PC and robot communicate via the [UR Client Library](https://github.com/UniversalRobots/Universal_Robots_Client_Library).


### 1.1 Robot

Install and set up the URCaps:
1. [`External Control URCap`](https://docs.universal-robots.com/Universal_Robots_ROS_Documentation/rolling/doc/ur_client_library/doc/setup/robot_setup.html#urcap-installation)
2. [`ToolComm Forwarder URCap`](https://github.com/UniversalRobots/Universal_Robots_ToolComm_Forwarder_URCap)


### 1.2 PC

#### Network

Follow the [Network setup](https://docs.universal-robots.com/Universal_Robots_ROS_Documentation/rolling/doc/ur_client_library/doc/setup/network_setup.html) instructions to set up the network communication between the robot and the PC:
1. Connect the robot to one Ethernet interface.
2. Set a static IP for the robot, e.g. `192.168.56.101` with netmask 24.
3. Set a static IP on your host PC interface, e.g. `192.168.56.105`.
4. On the UR tablet: `Installation` (header) -> `URCaps` -> `External Control` -> `Host IP`: set the IP of the PC that controls the robot, e.g. `192.168.56.105`


#### Kernel

Install the low-latency kernel and reboot:
```sh
sudo apt install linux-lowlatency
```

You can also install the real-time `PREEMPT_RT` kernel via `sudo apt install ubuntu-realtime` and set the [real-time permissions](https://docs.universal-robots.com/Universal_Robots_ROS_Documentation/rolling/doc/ur_client_library/doc/real_time.html#setup-user-privileges-to-use-real-time-scheduling). Note that this will conflict with the Nvidia driver and is not strictly necessary to run the UR, but it is recommended to improve the performance.


#### ROS

Install the [Universal_Robots ROS 2 driver](https://github.com/UniversalRobots/Universal_Robots_ROS2_Driver):
```sh
sudo apt install ros-lyrical-ur
```

Install the [Robotiq ROS 2 driver](https://github.com/robotiq/robotiq-ros):
```sh
echo "deb [trusted=yes] https://raw.githubusercontent.com/mul-cps/ur_robotiq/resolute-lyrical-amd64/ ./" | sudo tee /etc/apt/sources.list.d/mul-cps_ur_robotiq-resolute-lyrical-amd64.list
sudo apt update
sudo apt install ros-lyrical-robotiq-driver ros-lyrical-robotiq-controllers ros-lyrical-robotiq-description
```


## 2. Usage


### 2.1 UR PolyScope Tablet
1. boot the UR tablet
2. switch from `Local Control` to `Remote Control` (header right)
3. boot the robot:
    1. click `Power off` (red indicator in footer left)
    2. press `ON`, the robot will boot
    3. the indicator in the bottom left should be yellow (Idle)
    4. press `START` to unlock the breaks
4. at this stage, you can read the robot state via the ROS 2 node, but not control the robot yet

Alternatively, you can use ROS 2 services to start and stop the robot.


### 2.2 joint_trajectory_controller

Start the robot controller:
```sh
. /opt/ros/lyrical/setup.bash
ros2 launch ur_robot_driver ur_control.launch.py \
    ur_type:=ur3e \
    headless_mode:=True \
    launch_dashboard_client:=True \
    use_tool_communication:=true \
    tool_voltage:=24 \
    launch_rviz:=false \
    robot_ip:=192.168.56.101
```

Since we set `headless_mode:=True`, the `External Control URCap` will start automatically.

With `use_tool_communication:=true`, the RS485 interface of the tool flange is available at `/tmp/ttyUR`. `tool_voltage:=24` powers the device at the tool flange, e.g. the gripper.

With `launch_dashboard_client:=True` we are able to start and stop the robot via service calls:
```sh
# boot robot
ros2 service call /dashboard_client/power_on std_srvs/srv/Trigger
#  release breaks
ros2 service call /dashboard_client/brake_release std_srvs/srv/Trigger
# engage breaks and stop robot
ros2 service call /dashboard_client/power_off std_srvs/srv/Trigger
```

To send joint trajectories to the robot, the `joint_trajectory_controller` needs to be active.

Check the controllers:
```sh
ros2 control list_controllers
```

This should list the `joint_trajectory_controller` as `active`:
```sh
joint_trajectory_controller         joint_trajectory_controller/JointTrajectoryController            active
```
If the controller is not active or loaded, check that the the robot is running and the tablet is set to `Remote Control`.

Once the connection is established, you can send joint trajectories to the `joint_trajectory_controller`.


### 2.3 MoveIt

The `joint_trajectory_controller` needs to be active in order to control the robot via MoveIt. Alternatively, the robot can be controlled without MoveIt using alternative controllers.

Start MoveIt with RViz:
```sh
ros2 launch ur_moveit_config ur_moveit.launch.py ur_type:=ur3e launch_rviz:=true
```

You are now able to command the robot using the `ur_manipulator` planning group:
1. move the end-effector in RViz to a desired pose
2. click `Plan` to see the planned trajectory visualised in RViz
3. click `Execute` to send the trajectory to the real robot


### 2.4 Gripper

The Robotiq 2F-140 gripper is controlled via the `ros2_control` hardware component and controllers from [robotiq-ros](https://github.com/robotiq/robotiq-ros). It is connected to the tool communication interface at `/tmp/ttyUR` and started together with the robot by the launch file in [2.5](#25-launch-files).

Open and close the gripper via the `normalized_gripper_cmd` action, with positions from `0` (open) to `1` (closed):
```sh
# close
ros2 action send_goal -f /robotiq_gripper_controller/normalized_gripper_cmd \
    control_msgs/action/ParallelGripperCommand \
    "{command: {name: [finger_joint], position: [1.0]}}"
# open
ros2 action send_goal -f /robotiq_gripper_controller/normalized_gripper_cmd \
    control_msgs/action/ParallelGripperCommand \
    "{command: {name: [finger_joint], position: [0.0]}}"
```

The normalized position is approximately linear in the grasp width, i.e. `position = 1 - width / 0.14` for the 2F-140 with a stroke of 0.14 m. For example, to set a grasp width of 7 cm:
```sh
ros2 action send_goal -f /robotiq_gripper_controller/normalized_gripper_cmd \
    control_msgs/action/ParallelGripperCommand \
    "{command: {name: [finger_joint], position: [0.5]}}"
```

The `gripper_cmd` action of the same controller takes the `finger_joint` position in radian instead, from `0` (open) to `0.77` (closed). The gripper's status is published on `/robotiq_gripper_status_broadcaster/status`.


### 2.5 Launch Files

This repo contains launch files for conveniently starting all nodes at once:
```sh
ros2 launch ur_robotiq_bringup ur_robotiq.launch.py
```

This starts the UR driver with tool communication, the gripper and its controllers, and MoveIt with RViz. The gripper is activated once the robot is connected. To verify, `ros2 control list_hardware_components` should list `ur3e` and `RobotiqGripperHardwareInterface` with `label=active`.

If the gripper could not be activated, e.g. since it was not powered yet after booting the robot, restart the launch file.

Activating the gripper interrupts the `External Control` program on the robot, which the launch file therefore sends again afterwards. If the program stopped, e.g. MoveIt reports `CONTROL_FAILED` or `Cannot push a new trajectory while another is being executed`, and `/speed_scaling_state_broadcaster/speed_scaling` is `0`, send the program again manually:
```sh
ros2 service call /io_and_status_controller/resend_robot_program std_srvs/srv/Trigger
```

The controllers are configured by the controller files of `ur_robot_driver` and `robotiq_description`, extended by [`ur_robotiq_controllers.yaml`](ur_robotiq_description/config/ur_robotiq_controllers.yaml).

This launch file can be used with `use_mock_hardware:=true` to launch a `mock_components/GenericSystem` for the robot and the gripper without a real robot and test MoveIt:
```sh
ros2 launch ur_robotiq_bringup ur_robotiq.launch.py use_mock_hardware:=true
```


## 3. Calibration

The robot is factory calibration but the ROS 2 node does not use this calibration by default. See https://docs.universal-robots.com/Universal_Robots_ROS2_Documentation/doc/ur_robot_driver/ur_calibration/doc/usage.html on how to extract and use this calibration.

```sh
ros2 launch ur_calibration calibration_correction.launch.py robot_ip:=192.168.56.101 target_filename:="${HOME}/my_robot_calibration.yaml"
```

Store the configuration per serial number and load it via:

```sh
ros2 launch ur_robot_driver ur_control.launch.py ur_type:=ur3e robot_ip:=192.168.56.101 kinematics_params_file:="${HOME}/my_robot_calibration.yaml"
```
