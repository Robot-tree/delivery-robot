#!/usr/bin/env python
# -*- coding: utf-8 -*-

import rospy, cv2
from jetson_inference import detectNet
from jetson_utils import cudaFromNumpy
from sensor_msgs.msg import Image
from std_msgs.msg import String, Float32, Bool, Int32MultiArray
from cv_bridge import CvBridge

net = detectNet(argv=[
    '--model=/home/pa15/catkin_ws/src/delivery_vision/src/ssd-mobilenet.onnx',
    '--labels=/home/pa15/catkin_ws/src/delivery_vision/src/labels.txt',
    '--input-blob=input_0',
    '--output-cvg=scores',
    '--output-bbox=boxes'
])

kill = False
bridge = CvBridge()
detected_objects = {}  
frame_count = {}
MAX_MISSING_FRAMES = 10

def kill_callback(data):
    global kill
    kill = data.data

rospy.init_node("delivery_detectnet")
name_publisher = rospy.Publisher('/detectnet/name', String, queue_size=1)
accuracy_publisher = rospy.Publisher('/detectnet/accuracy', Float32, queue_size=1)
video_publisher = rospy.Publisher('/video', Image, queue_size=10)
bbox_publisher = rospy.Publisher('/detectnet/bbox', Int32MultiArray, queue_size=10)
stop_publisher = rospy.Publisher('/stop_signal', Bool, queue_size=1)
crosswalk_publisher = rospy.Publisher('/crosswalk', Bool, queue_size=1)
human_publisher = rospy.Publisher('/human', Bool, queue_size=1)
stopsign_publisher = rospy.Publisher('/stop', Bool, queue_size=1)
rospy.Subscriber('/kill', Bool, kill_callback, queue_size=1)

cap = cv2.VideoCapture("nvarguscamerasrc sensor-id=0 ! video/x-raw(memory:NVMM), width=(int)1280, height=(int)720, framerate=(fraction)30/1 ! "
                        "nvvidconv flip-method=2 ! video/x-raw, width=(int)640, height=(int)360, format=(string)BGRx ! "
                        "videoconvert ! video/x-raw, format=(string)BGR ! appsink")

def compute_iou(box1, box2):
    x1, y1, x2, y2 = box1
    x1_p, y1_p, x2_p, y2_p = box2

    xi1 = max(x1, x1_p)
    yi1 = max(y1, y1_p)
    xi2 = min(x2, x2_p)
    yi2 = min(y2, y2_p)

    inter_width = max(0, xi2 - xi1)
    inter_height = max(0, yi2 - yi1)
    intersection = inter_width * inter_height

    box1_area = (x2 - x1) * (y2 - y1)
    box2_area = (x2_p - x1_p) * (y2_p - y1_p)

    union = box1_area + box2_area - intersection
    iou = intersection / union if union > 0 else 0
    return iou

def is_duplicate_detection(detection):
    global detected_objects
    for obj_id, (prev_class, prev_bbox) in detected_objects.items():
        x1, y1, x2, y2 = prev_bbox
        dx1, dy1, dx2, dy2 = detection.Left, detection.Top, detection.Right, detection.Bottom

        iou = compute_iou((x1, y1, x2, y2), (dx1, dy1, dx2, dy2))
       
        if prev_class == net.GetClassDesc(detection.ClassID) and iou > 0.3:
            frame_count[obj_id] = 0  
            return True
    return False

while not rospy.is_shutdown():
    ret, frame = cap.read()
    if not ret:
        continue

    img_cuda = cudaFromNumpy(frame)
    detections = net.Detect(img_cuda)

    bbox_list = []
    for detection in detections:
        if detection.Confidence < 0.85:
            continue 
        
        name = net.GetClassDesc(detection.ClassID)

        if name in ["stop", "crosswalk"] and is_duplicate_detection(detection):
            continue

        frame_width = frame.shape[1]
        frame_height = frame.shape[0]

        center_x = (detection.Left + detection.Right) // 2
        center_y = (detection.Top + detection.Bottom) // 2

        if not (0 < center_y < frame_height * 0.5):
            continue  

        rospy.loginfo("탐지된 객체: %s (%.2f) FPS: %.1f" % (name, detection.Confidence, net.GetNetworkFPS()))
        name_publisher.publish(name)
        accuracy_publisher.publish(detection.Confidence)

        obj_id = len(detected_objects)
        detected_objects[obj_id] = (name, (int(detection.Left), int(detection.Top), int(detection.Right), int(detection.Bottom)))
        frame_count[obj_id] = 0     

        bbox_list.extend([int(detection.Left), int(detection.Top), int(detection.Right), int(detection.Bottom)])
        cv2.rectangle(frame, (int(detection.Left), int(detection.Top)),
                      (int(detection.Right), int(detection.Bottom)), (42, 42, 165), 2)

        if name in ["human", "stop", "crosswalk"]:
            stop_publisher.publish(True)
            if name == "human":
                human_publisher.publish(True)
  
            elif name == "stop":
                stopsign_publisher.publish(True)

            elif name == "crosswalk":
                crosswalk_publisher.publish(True)

    if bbox_list:
        bbox_msg = Int32MultiArray(data=bbox_list)
        bbox_publisher.publish(bbox_msg)

    to_remove = [obj_id for obj_id, count in frame_count.items() if count > MAX_MISSING_FRAMES]
    for obj_id in to_remove:
        detected_objects.pop(obj_id, None)
        frame_count.pop(obj_id, None)

    video_msg = bridge.cv2_to_imgmsg(frame, "bgr8")
    video_publisher.publish(video_msg)

    if kill == True:
        break

cv2.destroyAllWindows()
cap.release()

