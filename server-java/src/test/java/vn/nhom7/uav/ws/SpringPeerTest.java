package vn.nhom7.uav.ws;

import static java.util.concurrent.TimeUnit.SECONDS;
import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.timeout;
import static org.mockito.Mockito.verify;

import java.util.concurrent.CountDownLatch;
import org.junit.jupiter.api.Test;
import org.springframework.web.socket.CloseStatus;
import org.springframework.web.socket.WebSocketSession;

class SpringPeerTest {
    /** Trang nghẽn mạng: lần gửi chưa xong thì vẫn phải đóng được, và nơi gọi không phải chờ. */
    @Test void closeDoesNotWaitForAStuckSend() throws Exception {
        CountDownLatch never = new CountDownLatch(1), sending = new CountDownLatch(1);
        WebSocketSession session = mock(WebSocketSession.class);
        doAnswer(i -> { sending.countDown(); never.await(); return null; }).when(session).sendMessage(any());
        doAnswer(i -> { never.await(); return null; }).when(session).close(any());
        SpringPeer peer = new SpringPeer(session);
        Thread.ofVirtual().start(() -> { try { peer.sendText("x"); } catch (Exception ignored) { } });
        assertThat(sending.await(2, SECONDS)).isTrue();
        long start = System.nanoTime();
        peer.close(4409);
        assertThat(System.nanoTime() - start).isLessThan(SECONDS.toNanos(1));
        verify(session, timeout(2000)).close(new CloseStatus(4409));
        never.countDown();
    }
}
