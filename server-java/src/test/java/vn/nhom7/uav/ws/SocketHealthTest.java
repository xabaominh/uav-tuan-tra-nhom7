package vn.nhom7.uav.ws;

import static java.util.concurrent.TimeUnit.SECONDS;
import static org.assertj.core.api.Assertions.assertThat;
import static org.awaitility.Awaitility.await;

import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import vn.nhom7.uav.Fakes.FakePeer;
import vn.nhom7.uav.Fakes.MutableClock;

class SocketHealthTest {
    final MutableClock clock = new MutableClock();
    final SocketHealth health = new SocketHealth(clock);
    final AtomicInteger dead = new AtomicInteger();

    @Test void silentPeerIsDroppedAfter40Seconds() {
        health.track(new FakePeer(), dead::incrementAndGet);
        clock.advance(39);
        health.beat();
        assertThat(dead).hasValue(0);
        clock.advance(2);
        health.beat();
        health.beat();
        assertThat(dead).as("báo mất đúng một lần").hasValue(1);
    }

    @Test void peerThatAnswersStays() {
        FakePeer peer = new FakePeer();
        health.track(peer, dead::incrementAndGet);
        for (int i = 1; i <= 5; i++) {
            clock.advance(21);
            health.beat();
            int pings = i;
            await().atMost(2, SECONDS).until(() -> peer.pings() == pings);
            health.pong(peer);
        }
        assertThat(dead).hasValue(0);
    }

    /** Hỏi thăm một máy đang treo không được giữ chân nhịp của máy chủ. */
    @Test void hungPeerDoesNotBlockTheBeat() {
        health.track(new FakePeer().hang(), dead::incrementAndGet);
        clock.advance(21);
        long start = System.nanoTime();
        health.beat();
        assertThat(System.nanoTime() - start).isLessThan(SECONDS.toNanos(1));
    }

    @Test void untrackedPeerIsForgotten() {
        FakePeer peer = new FakePeer();
        health.track(peer, dead::incrementAndGet);
        health.untrack(peer);
        health.pong(peer);
        clock.advance(60);
        health.beat();
        assertThat(dead).hasValue(0);
    }
}
