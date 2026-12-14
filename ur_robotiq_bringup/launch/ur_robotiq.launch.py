"""Start a UR robot with a Robotiq gripper at its tool flange, and MoveIt.

The controllers are configured by the controller configurations of ur_robot_driver and
robotiq_description. ur_robotiq_controllers.yaml only adds what is specific to the combination
of both and is passed to all nodes, of which only the controller manager and the gripper's
controllers use it.

The gripper communicates via the UR tool communication device (/tmp/ttyUR), which only works
once the UR hardware is configured. The controller manager configures hardware components in
unspecified order, hence the gripper is kept 'unconfigured' at startup
(hardware_components_initial_state in ur_robotiq_controllers.yaml) and activated by the
hardware spawner. The controller manager only offers its services after it finished setting
the initial state of all hardware components, i.e. once the hardware spawner reaches it, the UR
hardware has been configured.

The gripper's controllers need its state interfaces and are therefore only spawned once the
gripper hardware is active.

Activating the gripper blocks the controller manager for about two seconds, during which the
UR's External Control program receives no commands, times out and stops. The program is
therefore sent again once the gripper is active.
"""

from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    ExecuteProcess,
    IncludeLaunchDescription,
    RegisterEventHandler,
    SetLaunchConfiguration,
)
from launch.conditions import IfCondition, UnlessCondition
from launch.event_handlers import OnProcessExit
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, NotSubstitution, PathJoinSubstitution
from launch_ros.actions import Node, SetParametersFromFile
from launch_ros.parameter_descriptions import ParameterFile
from launch_ros.substitutions import FindPackageShare

GRIPPER_HARDWARE = "RobotiqGripperHardwareInterface"

GRIPPER_CONTROLLERS = [
    "robotiq_joint_state_broadcaster",
    "robotiq_gripper_status_broadcaster",
    "robotiq_normalized_position_broadcaster",
    "robotiq_activation_controller",
    "robotiq_gripper_controller",
]


def generate_launch_description():
    ur_type = LaunchConfiguration("ur_type")
    robot_ip = LaunchConfiguration("robot_ip")
    use_mock_hardware = LaunchConfiguration("use_mock_hardware")

    description_package = FindPackageShare("ur_robotiq_description")
    robotiq_config = PathJoinSubstitution([FindPackageShare("robotiq_description"), "config"])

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

    gripper_hardware_spawner = Node(
        package="controller_manager",
        executable="hardware_spawner",
        name="robotiq_hardware_spawner",
        arguments=["--activate", GRIPPER_HARDWARE],
        output="screen",
    )

    def gripper_controllers_spawner(condition, config):
        # The spawner passes its own parameter files on to the controllers.
        return Node(
            package="controller_manager",
            executable="spawner",
            name="robotiq_controllers_spawner",
            parameters=[
                ParameterFile(PathJoinSubstitution([robotiq_config, config]), allow_substs=True)
            ],
            arguments=GRIPPER_CONTROLLERS,
            output="screen",
            condition=condition,
        )

    gripper_controllers_spawners = [
        gripper_controllers_spawner(UnlessCondition(use_mock_hardware), "robotiq_controllers.yaml"),
        # The mock hardware does not provide the gripper's object_status state interface.
        gripper_controllers_spawner(
            IfCondition(use_mock_hardware), "robotiq_controllers.mock.yaml"
        ),
    ]

    # io_and_status_controller rejects the request until the spawner of ur_control activated it.
    resend_robot_program = ExecuteProcess(
        name="resend_robot_program",
        cmd=[
            "bash",
            "-c",
            "for i in $(seq 30); do"
            " ros2 service call /io_and_status_controller/resend_robot_program"
            " std_srvs/srv/Trigger | grep -q success=True && exit 0; sleep 1;"
            " done; echo 'Could not resend the robot program'; exit 1",
        ],
        output="screen",
        condition=UnlessCondition(use_mock_hardware),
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

    return LaunchDescription(
        [
            DeclareLaunchArgument("ur_type", default_value="ur3e", description="Type of UR robot."),
            DeclareLaunchArgument(
                "robot_ip", default_value="192.168.56.101", description="IP of the UR robot."
            ),
            DeclareLaunchArgument(
                "use_mock_hardware",
                default_value="false",
                description="Use mock hardware for the UR robot and the gripper.",
            ),
            # substituted in robotiq_description's controller configurations
            SetLaunchConfiguration("gripper_joint", "finger_joint"),
            SetLaunchConfiguration("gripper_goal_tolerance", "0.02"),
            SetParametersFromFile(
                PathJoinSubstitution([description_package, "config", "ur_robotiq_controllers.yaml"])
            ),
            ur_control,
            gripper_hardware_spawner,
            # The hardware spawner also exits successfully when activating the hardware failed.
            # In that case, the controllers spawner reports the missing state interfaces.
            RegisterEventHandler(
                OnProcessExit(
                    target_action=gripper_hardware_spawner,
                    on_exit=[*gripper_controllers_spawners, resend_robot_program],
                )
            ),
            moveit,
        ]
    )
