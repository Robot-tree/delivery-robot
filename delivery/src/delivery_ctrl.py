#!/usr/bin/env python
# -*- coding: utf-8 -*- 

import rospy
import actionlib
from geometry_msgs.msg import PoseWithCovarianceStamped, Point, Quaternion, Pose
from move_base_msgs.msg import MoveBaseAction, MoveBaseGoal
from std_msgs.msg import Int8, Bool

# 전역 변수
target_room = -1  # 목표 방 번호 (-1: 목표 없음)
current_position = 0  # 현재 위치 (0: home, 1-4: rooms)
is_moving = False  # 이동 중 여부

# 안전 관련 변수
stop_signal = False
human = False
stop = False
crosswalk = False
traffic_Red = False
traffic_Green = False

# 위치 좌표 정의 (x, y, z_orientation, w_orientation)
# 실제 환경에 맞게 수정 필요
home_point  = (0.0,   0.0,    0.001,  0.999)      # (20.125, 16.358, -0.632, 0.774) # (-9.0, -5.0, 0.006, 0.999) # (0.0, 0.0, 0.805, 0.592)
room1_point = (2.350, 1.638,  0.697,  0.716)  # (20.500, 15.136, -0.987, 0.156) # (12.415, -0.423, 0.706, 0.707) # (-0.071, 0.229, 0.0, 1.0)
room2_point = (4.709, 1.511,  0.712,  0.701)  # (18.526, 14.283, -0.989, 0.141) # (21.448, -0.988, 0.704, 0.709) # (-1.214, -11.996, 0.0, 1.0)
room3_point = (5.212, 1.563, -0.006,  0.999) # (15.445, 13.636, 0.790, 0.612) # (22.558, -4.891, -0.005, 0.999) # (0.176, -28.064, -1.0, 0.0)
room4_point = (5.001, -0.211,  0.014,  0.999) # (15.266, 15.302, 0.142, 0.989) # (-9.000, -5.000, 0.006, 0.999) # (-2.278, -34.180, 0.0, 1.0)

point_array = [home_point, room1_point, room2_point, room3_point, room4_point]

def getAmclPose(data):
    """AMCL 위치 정보 수신"""
    pass  # 필요시 현재 위치 추적에 사용

def getTargetRoom(data):
    """목표 방 번호 수신"""
    global target_room, is_moving, client
    new_target = data.data
    room_name = get_room_name(new_target)
    
    # 이동 중이라면 현재 목표를 취소하고 새 목표 설정
    if is_moving and new_target != target_room:
        rospy.logwarn("⚠️ 이동 중 새로운 목표 수신! 현재 목표 취소")
        client.cancel_all_goals()
        rospy.sleep(0.5)
    
    target_room = new_target
    rospy.loginfo("🎯 새로운 목표: {}".format(room_name))

# 안전 관련 콜백 함수들
def getStopSignal(data):
    global stop_signal
    stop_signal = data.data
   
def getCrosswalk(data):
    global crosswalk
    crosswalk = data.data
   
def getHuman(data):
    global human
    human = data.data
   
def getStop(data):
    global stop
    stop = data.data

def getTrafficRed(data):
    global traffic_Red
    traffic_Red = data.data
    
def getTrafficGreen(data):
    global traffic_Green
    traffic_Green = data.data

def get_room_name(position):
    """방 번호를 방 이름으로 변환"""
    names = {
        0: 'Home',
        1: 'room1',
        2: 'room2',
        3: 'room3',
        4: 'room4'
    }
    return names.get(position, 'Unknown')

def pubNavGoal(pose, room_num):
    """내비게이션 목표 설정 및 이동"""
    global client, stop_signal, human, stop, traffic_Red, traffic_Green, crosswalk, is_moving
    
    is_moving = True
    client.wait_for_server()
    
    # 목표 설정
    goal = MoveBaseGoal()
    goal.target_pose.header.frame_id = "map"
    goal.target_pose.header.stamp = rospy.Time.now()
    goal.target_pose.pose = Pose(Point(pose[0], pose[1], 0), Quaternion(0, 0, pose[2], pose[3]))
    
    room_name = get_room_name(room_num)
    rospy.loginfo("🚀 {} 이동 시작".format(room_name))
    
    client.send_goal(goal)
    current_goal = pose
    rospy.sleep(1)
    
    # 이동 중 안전 체크
    while client.get_state() == actionlib.GoalStatus.ACTIVE:
        # 정지 신호 또는 신호등 처리
        if ((stop_signal and (stop or crosswalk)) or traffic_Red) and (current_goal is not None):
            if stop:
                rospy.logwarn("⚠️ 정지 신호 감지! 5초 대기")
                stop = False
            elif crosswalk:
                rospy.logwarn("⚠️ 횡단보도 감지! 5초 대기")
                crosswalk = False
            elif traffic_Red:
                rospy.logwarn("🛑 빨간불 감지! 대기")
            
            client.cancel_all_goals()

            if stop_signal:
                for i in range(5, 0, -1):
                    rospy.loginfo("⏳ {}초 남음...".format(i))
                    rospy.sleep(1)
                stop_signal = False
                rospy.loginfo("✅ 다시 이동")
                client.send_goal(goal)
        
            elif traffic_Red:
                rospy.loginfo("🚦 초록불 대기 중...")
                while True:
                    msg = rospy.wait_for_message("/traffic_green", Bool) 
                    if msg.data: 
                        break
                    rospy.sleep(1)
                rospy.loginfo("✅ 초록불! 이동")
                traffic_Green = False
                traffic_Red = False
                client.send_goal(goal)
                
        elif stop_signal and human and (current_goal is not None):
            rospy.logwarn("⚠️ 보행자 감지! 안전 대기")
            human = False
    
        rospy.sleep(0.5)
    
    # 이동 결과 확인
    client.wait_for_result()
    final_state = client.get_state()
    
    is_moving = False
    
    if final_state == actionlib.GoalStatus.SUCCEEDED:
        rospy.loginfo("✅ {} 도착 완료".format(room_name))
        return True
    else:
        rospy.logwarn("⚠️ 이동 상태: {} (취소됨 또는 실패)".format(final_state))
        return False

# ROS 노드 초기화
rospy.init_node("simple_delivery_ctrl")
rate = rospy.Rate(10)

# Subscriber 설정
rospy.Subscriber("/amcl_pose", PoseWithCovarianceStamped, getAmclPose, queue_size=1)
rospy.Subscriber("/target_room", Int8, getTargetRoom, queue_size=1)

# 안전 관련 Subscriber
rospy.Subscriber("/stop_signal", Bool, getStopSignal, queue_size=1)
rospy.Subscriber("/crosswalk", Bool, getCrosswalk, queue_size=1)
rospy.Subscriber("/human", Bool, getHuman, queue_size=1)
rospy.Subscriber("/stop", Bool, getStop, queue_size=1)
rospy.Subscriber("/traffic_red", Bool, getTrafficRed, queue_size=1)
rospy.Subscriber("/traffic_green", Bool, getTrafficGreen, queue_size=1)

# Action 클라이언트 설정
client = actionlib.SimpleActionClient("move_base", MoveBaseAction)

rospy.loginfo("="*50)
rospy.loginfo("🤖 간단 배달 제어 노드 시작")
rospy.loginfo("="*50)

# 메인 루프
while not rospy.is_shutdown():
    # 목표가 설정되고, 현재 이동 중이 아닐 때 이동 시작
    # 이동 중에도 새 목표가 설정되면 기존 이동을 취소하고 새 목표로 이동
    if target_room >= 0 and not is_moving:
        rospy.loginfo("="*50)
        rospy.loginfo("🎯 이동 명령 수신: {} → {}".format(
            get_room_name(current_position),
            get_room_name(target_room)
        ))
        rospy.loginfo("="*50)
        
        # 목표 위치로 이동
        success = pubNavGoal(point_array[target_room], target_room)
        
        # 성공 여부와 관계없이 현재 위치를 목표로 업데이트
        # (취소되었어도 다음 목표는 현재 목표 기준으로 설정)
        if success:
            current_position = target_room
            rospy.loginfo("✅ 현재 위치 업데이트: {}".format(get_room_name(current_position)))
        else:
            # 취소된 경우에도 위치는 그대로 유지
            rospy.loginfo("⚠️ 이동이 취소되었습니다. 현재 위치: {}".format(get_room_name(current_position)))
        
        # 목표 초기화
        target_room = -1
        rospy.loginfo("⏸️ 다음 명령 대기 중...")
    
    rate.sleep()
