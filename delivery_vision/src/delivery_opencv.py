#!/usr/bin/env python
# -*- coding: utf-8 -*-
import rospy
import cv2
import numpy as np
from sensor_msgs.msg import Image
from std_msgs.msg import Bool
from cv_bridge import CvBridge
import time

bridge = CvBridge()
src = None
warp_display_time = None
warp_src = None  
warp_active = False
stop_signal = False        
current_goal = None
human = False
stop = False
crosswalk = False
traffic_Red = False
traffic_Green = False
red_display_time = 0
green_display_time = 0
stop_display_time = 0
crosswalk_display_time = 0
human_display_time = 0


def video_callback(data):
    global src
    src = bridge.imgmsg_to_cv2(data, "bgr8")
   
def getStopSignal(data):
    global stop_signal
    stop_signal = data.data
   
def getCrosswalk(data):
    global crosswalk, crosswalk_display_time
    crosswalk = data.data
    if crosswalk:
        crosswalk_display_time = time.time() + 5
   
def getHuman(data):
    global human, human_display_time
    human = data.data
    if human:
        human_display_time = time.time() + 5

def getStop(data):
    global stop, stop_display_time
    stop = data.data
    if stop:
        stop_display_time = time.time() + 5

def getTrafficRed(data):
    global traffic_Red, red_display_time
    traffic_Red = data.data
    if traffic_Red:
        red_display_time = time.time() + 1

def getTrafficGreen(data):
    global traffic_Green, green_display_time
    traffic_Green = data.data
    if traffic_Green:
        green_display_time = time.time() + 1

def detect_traffic_light(img):
    global red_display_time, green_display_time, traffic_Red, traffic_Green

    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)

    height, width, _ = img.shape

    roi_x, roi_y = 0, 0
    roi_width, roi_height = width, height//2
    roi = hsv[roi_y:roi_y + roi_height, roi_x:roi_x + roi_width]

    lower_red, upper_red = np.array([150, 80, 200]), np.array([200, 255, 255])
    lower_green, upper_green = np.array([40, 60, 200]), np.array([150, 255, 255])

    red_mask = cv2.inRange(roi, lower_red, upper_red)
    green_mask = cv2.inRange(roi, lower_green, upper_green)

    red_contours, _ = cv2.findContours(red_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    green_contours, _ = cv2.findContours(green_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    red_detected = any(cv2.contourArea(cnt) > 500 for cnt in red_contours)  
    green_detected = any(cv2.contourArea(cnt) > 500 for cnt in green_contours)  

    if red_detected:
        traffic_Red_Publisher.publish(True)
   
    else:
        traffic_Red = False
        traffic_Red_Publisher.publish(False)

    if green_detected:
        traffic_Green_Publisher.publish(True)
    else:
        traffic_Green = False
        traffic_Green_Publisher.publish(False)
       
def find_crosswalk(img):
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 50, 150)

    contours, hierarchy = cv2.findContours(edges, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    rectangles = []

    for i, cnt in enumerate(contours):
        if hierarchy[0][i][3] != -1:
            continue

        approx = cv2.approxPolyDP(cnt, 0.02 * cv2.arcLength(cnt, True), True)
        area = cv2.contourArea(cnt)

        if len(approx) == 4 and area > 3000:  
            rectangles.append(approx.reshape(4, 2))

    if not rectangles:
        return None

    rectangles.sort(key=lambda r: np.mean(r[:, 1]))  

    all_points = np.vstack(rectangles)
    x_min, y_min = np.min(all_points, axis=0)
    x_max, y_max = np.max(all_points, axis=0)

    return np.float32([
        [x_min, y_min], [x_max, y_min],
        [x_min, y_max], [x_max, y_max]
    ])

rospy.init_node('delivery_opencv')
rospy.Subscriber('/video', Image, video_callback, queue_size=1)
traffic_Red_Publisher = rospy.Publisher('/traffic_red', Bool, queue_size=1)
traffic_Green_Publisher = rospy.Publisher('/traffic_green', Bool, queue_size=1)
rospy.Subscriber("/stop_signal", Bool, getStopSignal, queue_size=1)
rospy.Subscriber("/crosswalk", Bool, getCrosswalk, queue_size=1)
rospy.Subscriber("/human", Bool, getHuman, queue_size=1)
rospy.Subscriber("/stop", Bool, getStop, queue_size=1)
rospy.Subscriber("/traffic_red", Bool, getTrafficRed, queue_size=1)
rospy.Subscriber("/traffic_green", Bool, getTrafficGreen, queue_size=1)

# 경고 이미지 로드
red_light_img = cv2.imread('/home/pa15/catkin_ws/src/delivery_vision/images/red_light.png', cv2.IMREAD_UNCHANGED)
green_light_img = cv2.imread('/home/pa15/catkin_ws/src/delivery_vision/images/green_light.png', cv2.IMREAD_UNCHANGED)
stop_sign_img = cv2.imread('/home/pa15/catkin_ws/src/delivery_vision/images/stop_sign.png', cv2.IMREAD_UNCHANGED)
crosswalk_img = cv2.imread('/home/pa15/catkin_ws/src/delivery_vision/images/crosswalk.png', cv2.IMREAD_UNCHANGED)
human_img = cv2.imread('/home/pa15/catkin_ws/src/delivery_vision/images/human.png', cv2.IMREAD_UNCHANGED)

# 경고 이미지 크기 조정
icon_size = (510, 170)
red_light_img = cv2.resize(red_light_img, icon_size)
green_light_img = cv2.resize(green_light_img, icon_size)
stop_sign_img = cv2.resize(stop_sign_img, icon_size)
crosswalk_img = cv2.resize(crosswalk_img, icon_size)
human_img = cv2.resize(human_img, icon_size)

def overlay_image(background, overlay, x, y):
    """ 배경 이미지에 오버레이 이미지를 합성 """
    h, w, _ = overlay.shape
    if x + w > background.shape[1] or y + h > background.shape[0]:
        return background 
   
    alpha_mask = overlay[:, :, 3] / 255.0  
    for c in range(3):  
        background[y:y+h, x:x+w, c] = (1 - alpha_mask) * background[y:y+h, x:x+w, c] + alpha_mask * overlay[:, :, c]

    return background

def display_traffic_text(frame):
    global stop_display_time, crosswalk_display_time, human_display_time, stop, crosswalk, human

    img_height, img_width, _ = frame.shape  

    margin_x = 68  # 화면 왼쪽 여백
    margin_y = 170  # 화면 아래 여백

    icon_x = margin_x  # 아이콘을 왼쪽에 배치
    icon_y = img_height - margin_y - 30  # 아이콘 위치 조정

    if time.time() < red_display_time:
        frame = overlay_image(frame, red_light_img, icon_x, icon_y)

    if time.time() < green_display_time:
        frame = overlay_image(frame, green_light_img, icon_x, icon_y)

    if stop and time.time() < stop_display_time:
        frame = overlay_image(frame, stop_sign_img, icon_x, icon_y)

    if crosswalk and time.time() < crosswalk_display_time:
        frame = overlay_image(frame, crosswalk_img, icon_x, icon_y)

    if human and time.time() < human_display_time:
        frame = overlay_image(frame, human_img, icon_x, icon_y)


while src is None:
    rospy.sleep(0.1)

width, height = 640, 480

rate = rospy.Rate(10)

while not rospy.is_shutdown():
    frame = src.copy()

    detect_traffic_light(frame)
    display_traffic_text(frame)

    crosswalk_points = find_crosswalk(frame)

    if crosswalk_points is not None:
        src_points = crosswalk_points
        goal_points = np.float32([
            [10, 100], [630, 100],
            [10, 470], [630, 470]
        ])

        kernel = cv2.getPerspectiveTransform(src_points, goal_points)
        warp_src = cv2.warpPerspective(frame, kernel, (width, height))

        for point in crosswalk_points:
            cv2.circle(frame, tuple(point.astype(int)), 5, (0, 0, 255), -1)

        warp_display_time = time.time()
        warp_active = True  

    cv2.imshow('Original Frame', frame)  

    if warp_active and time.time() - warp_display_time < 3:
        cv2.imshow('Warped Crosswalk', warp_src)
    else:
        warp_active = False  

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break  

    rate.sleep()
   
cv2.destroyAllWindows()
