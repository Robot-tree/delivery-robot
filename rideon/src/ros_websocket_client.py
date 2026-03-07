#!/usr/bin/env python
# -*- coding: utf-8 -*-
import rospy
import json
from twisted.internet import reactor
from autobahn.twisted.websocket import WebSocketClientProtocol, WebSocketClientFactory
from std_msgs.msg import Int8

class SimpleRobotWebSocketClient(WebSocketClientProtocol):
    def __init__(self):
        super(SimpleRobotWebSocketClient, self).__init__()
        # ROS 퍼블리셔: 목표 방 번호 전송
        self.target_room_pub = rospy.Publisher('/target_room', Int8, queue_size=1)
        self.last_target = None  # 마지막 발행한 목표 기억
        self.message_count = 0   # 메시지 카운트
        
    def onConnect(self, response):
        rospy.loginfo("✅ 서버 연결됨: {}".format(response.peer))
       
    def onOpen(self):
        rospy.loginfo("🔌 WebSocket 연결 열림")
        # 🎉 도착 알림 구독
        rospy.Subscriber('/robot_arrival', Int8, self.onRobotArrival, queue_size=1)
        rospy.loginfo("🎉 도착 알림 구독 시작")

    def onMessage(self, payload, isBinary):
        if not isBinary:
            try:
                msg = json.loads(payload.decode('utf8'))
                self.message_count += 1
                
                # 📊 모든 메시지 로그 (디버깅용)
                rospy.loginfo("📥 메시지 #{}: type={}, status={}, position={}".format(
                    self.message_count,
                    msg.get('type'),
                    msg.get('status'),
                    msg.get('position')
                ))
                
                # 로봇 상태 업데이트 메시지 처리
                if msg.get('type') == 'robot_update':
                    status = msg.get('status')
                    target_room = msg.get('position')
                    
                    rospy.loginfo("🔍 상태 체크: status={}, target={}, last={}".format(
                        status, target_room, self.last_target
                    ))
                    
                    # 이동 시작 시에만 토픽 발행 (목표가 변경되었을 때만)
                    if status == 'busy' and target_room != self.last_target:
                        # ROS 토픽으로 목표 방 번호 발행
                        room_msg = Int8()
                        room_msg.data = target_room
                        self.target_room_pub.publish(room_msg)
                        
                        # 마지막 목표 저장
                        self.last_target = target_room
                        room_name = self.get_room_name(target_room)
                        rospy.loginfo("🎯 ✅ 토픽 발행: {}".format(room_name))
                    
                    elif status == 'busy' and target_room == self.last_target:
                        rospy.loginfo("⏭️ 중복 방지: 이미 목표 {}로 설정됨".format(target_room))
                    
                    # 이동 완료 시 초기화
                    elif status == 'available':
                        rospy.loginfo("✅ 이동 완료, last_target 초기화")
                        self.last_target = None
                            
            except Exception as e:
                rospy.logerr("❌ 메시지 처리 오류: {}".format(e))

    def onRobotArrival(self, msg):
        """로봇 도착 알림 수신 및 서버로 전송"""
        arrival_position = msg.data
        room_name = self.get_room_name(arrival_position)
        rospy.loginfo("🎉 도착 알림 수신: {}".format(room_name))
        
        # 서버로 도착 완료 신호 전송
        try:
            arrival_message = json.dumps({
                'action': 'arrival_complete',
                'position': arrival_position
            })
            self.sendMessage(arrival_message.encode('utf8'), isBinary=False)
            rospy.loginfo("📤 서버로 도착 알림 전송: {}".format(room_name))
        except Exception as e:
            rospy.logerr("❌ 도착 알림 전송 오류: {}".format(e))

    def get_room_name(self, position):
        names = {
            0: 'Home',
            1: 'room1',
            2: 'room2',
            3: 'room3',
            4: 'room4'
        }
        return names.get(position, 'Unknown')

    def onClose(self, wasClean, code, reason):
        rospy.logwarn("🔌 WebSocket 연결 종료: {}".format(reason))

def main():
    rospy.init_node('simple_websocket_client', anonymous=True)
    
    # WebSocket URI 파라미터로 가져오기 (기본값: localhost:3000)
    websocket_uri = rospy.get_param('~websocket_uri', 'ws://localhost:3000')
    rospy.loginfo("🌐 연결 시도: {}".format(websocket_uri))
    
    # WebSocket 팩토리 생성
    factory = WebSocketClientFactory(websocket_uri)
    factory.protocol = SimpleRobotWebSocketClient
    
    # URI 파싱
    try:
        from urllib.parse import urlparse  # Python 3
    except ImportError:
        from urlparse import urlparse  # Python 2
    
    parsed_uri = urlparse(websocket_uri)
    host = parsed_uri.hostname
    port = parsed_uri.port or 3000
    
    # TCP 연결
    reactor.connectTCP(host, port, factory)
    
    # Reactor를 별도 스레드에서 실행
    from threading import Thread
    thread = Thread(target=reactor.run, args=(False,))
    thread.daemon = True
    thread.start()
    
    rospy.loginfo("="*60)
    rospy.loginfo("🐛 디버그 모드 WebSocket 클라이언트 시작")
    rospy.loginfo("="*60)
    rospy.spin()

if __name__ == "__main__":
    try:
        main()
    except rospy.ROSInterruptException:
        pass
    finally:
        if reactor.running:
            reactor.stop()
