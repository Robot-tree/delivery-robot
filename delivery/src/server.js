const express = require('express');
const http = require('http');
const WebSocket = require('ws');
const path = require('path');

const app = express();
const server = http.createServer(app);
const wss = new WebSocket.Server({ server });

// 정적 파일 제공
app.use(express.static('public'));

// 메인 페이지 라우트
app.get('/', (req, res) => {
    res.sendFile(path.join(__dirname, 'public', 'simple_user.html'));
});

// 로봇 상태
let robotStatus = 'available'; // 'available' or 'busy'
let currentPosition = 0; // 0 = home, 1-4 = rooms
let isMoving = false; // 이동 중 플래그

// 클라이언트 연결 관리
wss.on('connection', (ws) => {
    console.log('✅ 새 클라이언트 연결됨');

    // 연결 활성 상태 체크
    ws.isAlive = true;
    ws.on('pong', () => { ws.isAlive = true; });

    // 초기 상태 전송
    ws.send(JSON.stringify({
        type: 'initial_state',
        status: robotStatus,
        position: currentPosition
    }));

    // 메시지 수신 처리
    ws.on('message', async (message) => {
        try {
            const data = JSON.parse(message);
            console.log('📥 수신된 메시지:', data);

            switch(data.action) {
                case 'move_to_room':
                    await handleMoveToRoom(ws, data.room);
                    break;
                default:
                    console.log('⚠️ 알 수 없는 액션:', data.action);
            }
        } catch (error) {
            console.error('❌ 메시지 처리 오류:', error);
            ws.send(JSON.stringify({
                type: 'error',
                message: '메시지 처리에 실패했습니다'
            }));
        }
    });

    ws.on('close', () => {
        console.log('❌ 클라이언트 연결 종료됨');
    });

    ws.on('error', (error) => {
        console.error('❌ WebSocket 오류:', error);
    });
});

// 방으로 이동 처리
async function handleMoveToRoom(ws, targetRoom) {
    // 입력 검증
    if (typeof targetRoom !== 'number' || targetRoom < 0 || targetRoom > 4) {
        ws.send(JSON.stringify({
            type: 'move_response',
            success: false,
            message: '잘못된 방 번호입니다'
        }));
        return;
    }

    // 이미 이동 중인 경우 - 새로운 목표로 변경 허용
    if (isMoving) {
        console.log(`🔄 이동 중 목표 변경: ${getRoomName(currentPosition)} → ${getRoomName(targetRoom)}`);
    }

    try {
        const roomName = getRoomName(targetRoom);
       
        // ⭐ 핵심: 이동 시작 시 한 번만 브로드캐스트
        robotStatus = 'busy';
        isMoving = true;
       
        // position을 목표로 설정하고 브로드캐스트 (ROS에게 전달)
        const moveMessage = {
            type: 'robot_update',
            status: 'busy',
            position: targetRoom,  // 목표 위치
            timestamp: new Date().toISOString()
        };
       
        broadcastMessage(moveMessage);
        console.log(`🚀 이동 시작: ${getRoomName(currentPosition)} → ${roomName}`);

        // 이동 시뮬레이션 (실제로는 ROS가 처리)
        await simulateMovement(targetRoom);

        // ⭐ 이동 완료: 위치 업데이트 및 상태 변경
        currentPosition = targetRoom;
        robotStatus = 'available';
        isMoving = false;
       
        // 완료 메시지 브로드캐스트
        const completeMessage = {
            type: 'robot_update',
            status: 'available',
            position: currentPosition,
            timestamp: new Date().toISOString()
        };
       
        broadcastMessage(completeMessage);
        console.log(`✅ 이동 완료: ${roomName}`);

        // 완료 알림
        broadcastMessage({
            type: 'move_response',
            success: true,
            message: `${roomName} 도착 완료`
        });

    } catch (error) {
        console.error('❌ 이동 중 오류 발생:', error);
        robotStatus = 'available';
        isMoving = false;
        broadcastRobotUpdate();
       
        ws.send(JSON.stringify({
            type: 'move_response',
            success: false,
            message: '이동 중 오류가 발생했습니다'
        }));
    }
}

// 방 이름 가져오기
function getRoomName(position) {
    const names = {
        0: 'Home',
        1: 'room1',
        2: 'room2',
        3: 'room3',
        4: 'room4'
    };
    return names[position] || 'Unknown';
}

// 이동 시뮬레이션
function simulateMovement(targetRoom) {
    return new Promise((resolve) => {
        // 이동 시간: 3초
        const moveTime = 3000;
        setTimeout(resolve, moveTime);
    });
}

// 모든 클라이언트에게 로봇 상태 브로드캐스트
function broadcastRobotUpdate() {
    const message = JSON.stringify({
        type: 'robot_update',
        status: robotStatus,
        position: currentPosition,
        timestamp: new Date().toISOString()
    });

    wss.clients.forEach((client) => {
        if (client.readyState === WebSocket.OPEN) {
            try {
                client.send(message);
            } catch (error) {
                console.error('❌ 브로드캐스트 오류:', error);
            }
        }
    });
}

// 모든 클라이언트에게 메시지 브로드캐스트
function broadcastMessage(message) {
    const messageStr = JSON.stringify(message);

    wss.clients.forEach((client) => {
        if (client.readyState === WebSocket.OPEN) {
            try {
                client.send(messageStr);
            } catch (error) {
                console.error('❌ 브로드캐스트 오류:', error);
            }
        }
    });
}

// 클라이언트 연결 상태 체크 (30초마다)
const heartbeatInterval = setInterval(() => {
    wss.clients.forEach((ws) => {
        if (!ws.isAlive) {
            console.log('💀 비활성 클라이언트 제거');
            return ws.terminate();
        }
        ws.isAlive = false;
        ws.ping(() => {});
    });
}, 30000);

// 서버 종료 시 정리
process.on('SIGTERM', () => {
    console.log('🛑 서버 종료 중...');
    clearInterval(heartbeatInterval);
    server.close(() => {
        console.log('✅ 서버 종료 완료');
        process.exit(0);
    });
});

// 서버 시작
const PORT = process.env.PORT || 3000;
server.listen(PORT, () => {
    console.log('='.repeat(50));
    console.log(`🤖 로봇 제어 서버 실행 중`);
    console.log(`📡 포트: ${PORT}`);
    console.log(`🌐 URL: http://localhost:${PORT}`);
    console.log('='.repeat(50));
});

