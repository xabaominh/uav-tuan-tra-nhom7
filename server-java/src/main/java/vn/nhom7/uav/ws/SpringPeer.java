package vn.nhom7.uav.ws;

import java.io.IOException;
import java.util.concurrent.locks.ReentrantLock;
import org.springframework.web.socket.BinaryMessage;
import org.springframework.web.socket.CloseStatus;
import org.springframework.web.socket.PingMessage;
import org.springframework.web.socket.TextMessage;
import org.springframework.web.socket.WebSocketMessage;
import org.springframework.web.socket.WebSocketSession;

public class SpringPeer implements Peer {
    private final WebSocketSession session;
    private final ReentrantLock sending = new ReentrantLock();      // phiên của Spring không cho gửi song song

    public SpringPeer(WebSocketSession session) {
        this.session = session;
    }

    private void send(WebSocketMessage<?> message) throws IOException {
        sending.lock();
        try {
            session.sendMessage(message);
        } finally {
            sending.unlock();
        }
    }

    @Override
    public void sendText(String text) throws IOException {
        send(new TextMessage(text));
    }

    @Override
    public void sendBytes(byte[] data) throws IOException {
        send(new BinaryMessage(data));
    }

    @Override
    public void ping() throws IOException {
        send(new PingMessage());
    }

    /** Không lấy khóa gửi: chính lần gửi đang kẹt là lý do phải đóng. */
    @Override
    public void close(int code) {
        Thread.ofVirtual().start(() -> {
            try {
                session.close(new CloseStatus(code));
            } catch (IOException | RuntimeException e) {
                // đã đứt sẵn rồi
            }
        });
    }
}
