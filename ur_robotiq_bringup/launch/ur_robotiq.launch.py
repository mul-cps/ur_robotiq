"""Start a UR robot with a Robotiq gripper at its tool flange, and MoveIt."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import UnlessCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, NotSubstitution, PathJoinSubstitution
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    ur_type = LaunchConfiguration("ur_type")
    robot_ip = LaunchConfiguration("robot_ip")
    use_mock_hardware = LaunchConfiguration("use_mock_hardware")

    description_package = FindPackageShare("ur_robotiq_description")

    ur_control = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            PathJoinSubstitution(
                [FindPackageShare("ur_robot_driver"), "launch", "ur_control.launch.py"]
            )
        ),
        launch_arguments={
            "ur_type": ur_type,
            "robot_ip": robot_ip,
            "use_mock_hardware": use_mock_hardware,
            "description_file": PathJoinSubstitution(
                [description_package, "urdf", "ur_robotiq.urdf.xacro"]
            ),
            "headless_mode": "true",
            "launch_dashboard_client": "true",
            # expose the tool's RS485 interface at /tmp/ttyUR
            "use_tool_communication": NotSubstitution(use_mock_hardware),
            "launch_rviz": "false",
        }.items(),
    )

    moveit = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            PathJoinSubstitution(
                [FindPackageShare("ur_robotiq_bringup"), "launch", "ur_moveit.launch.py"]
            )
        ),
        launch_arguments={
            "launch_rviz": "true",
            "srdf_file": PathJoinSubstitution(
                [description_package, "srdf", "ur_robotiq.srdf.xacro"]
            ),
        }.items(),
    )

    gripper = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            PathJoinSubstitution(
                [
                    FindPackageShare("robotiq_2f_urcap_adapter"),
                    "launch",
                    "robotiq_2f140_urcap_adapter_launch.py",
                ]
            )
        ),
        launch_arguments={"robot_ip": robot_ip}.items(),
        condition=UnlessCondition(use_mock_hardware),
    )

    return LaunchDescription(
        [
            DeclareLaunchArgument("ur_type", default_value="ur3e", description="Type of UR robot."),
            DeclareLaunchArgument(
                "robot_ip", default_value="192.168.56.101", description="IP of the UR robot."
            ),
            DeclareLaunchArgument(
                "use_mock_hardware",
                default_value="false",
                description="Use mock hardware for the UR robot.",
            ),
            ur_control,
            moveit,
            gripper,
        ]
    )
