#!/usr/bin/env python
# -*- coding: utf-8 -*-

import rospy
from std_msgs.msg import Bool
import RPi.GPIO as GPIO
import time

# Motor pins
ENA = 37
IN1 = 35
IN2 = 33

class BasketMotorController:
    def __init__(self):
        # Setup GPIO
        GPIO.setmode(GPIO.BOARD)
        GPIO.setup(ENA, GPIO.OUT, initial=GPIO.LOW)
        GPIO.setup(IN1, GPIO.OUT, initial=GPIO.LOW)
        GPIO.setup(IN2, GPIO.OUT, initial=GPIO.LOW)

        # Enable motor driver
        GPIO.output(ENA, GPIO.HIGH)

        # Subscribe to topic
        rospy.Subscriber('/basket_open', Bool, self.callback)
        rospy.loginfo("Basket motor controller initialized. Waiting for /basket_open messages...")
        self.state = False
        
    def forward(self):
        rospy.loginfo("Basket OPEN → Motor FORWARD")
        GPIO.output(IN1, GPIO.HIGH)
        GPIO.output(IN2, GPIO.LOW)

    def backward(self):
        rospy.loginfo("Basket CLOSED → Motor BACKWARD")
        GPIO.output(IN1, GPIO.LOW)
        GPIO.output(IN2, GPIO.HIGH)

    def stop(self):
        rospy.loginfo("Motor STOP")
        GPIO.output(IN1, GPIO.LOW)
        GPIO.output(IN2, GPIO.LOW)

    def callback(self, msg):
        if msg.data == True and self.state == False:     # True → open
            self.forward()
            self.state = True
        elif msg.data == False and self.state == True:   # False → close
            self.backward()
            self.state = False
        else:
            rospy.loginfo("Wrong order")


def main():
    rospy.init_node('basket_motor_controller', anonymous=True)
    controller = BasketMotorController()

    # Keep running until shutdown
    try:
        rospy.spin()
    except rospy.ROSInterruptException:
        pass
    finally:
        controller.stop()
        GPIO.output(ENA, GPIO.LOW)
        GPIO.cleanup()
        rospy.loginfo("GPIO cleanup complete. Node shutting down.")

if __name__ == '__main__':
    main()


'''
#!/usr/bin/env python

import RPi.GPIO as GPIO
import time

# for 1st Motor on ENA
ENA = 37
IN1 = 35
IN2 = 33

# time
t = 20

# set pin numbers to the board's
GPIO.setmode(GPIO.BOARD)

# initialize EnA, In1 and In2
GPIO.setup(ENA, GPIO.OUT, initial=GPIO.LOW)
GPIO.setup(IN1, GPIO.OUT, initial=GPIO.LOW)
GPIO.setup(IN2, GPIO.OUT, initial=GPIO.LOW)

# Stop
GPIO.output(ENA, GPIO.HIGH)
GPIO.output(IN1, GPIO.LOW)
GPIO.output(IN2, GPIO.LOW)
time.sleep(1)

# Forward
GPIO.output(IN1, GPIO.HIGH)
GPIO.output(IN2, GPIO.LOW)
time.sleep(t)

# Stop
GPIO.output(IN1, GPIO.LOW)
GPIO.output(IN2, GPIO.LOW)
time.sleep(1)

# Backward
GPIO.output(IN1, GPIO.LOW)
GPIO.output(IN2, GPIO.HIGH)
time.sleep(t)

# Stop
GPIO.output(ENA, GPIO.LOW)
GPIO.output(IN1, GPIO.LOW)
GPIO.output(IN2, GPIO.LOW)
time.sleep(1)

GPIO.cleanup()
'''
