package vn.nhom7.uav.camera;

import static java.util.concurrent.TimeUnit.SECONDS;
import static org.assertj.core.api.Assertions.assertThat;
import static org.awaitility.Awaitility.await;

import java.nio.file.Path;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import vn.nhom7.uav.Fakes.FakePeer;
import vn.nhom7.uav.service.impl.Rig;
import vn.nhom7.uav.ws.SocketHealth;

class CameraHubTest {
    @TempDir Path dir;
    Rig rig;
    SocketHealth health;
    CameraHub hub;

    @BeforeEach void open() {
        rig = new Rig(dir);
        health = new SocketHealth(rig.clock);
        hub = hub(null);
    }

    CameraHub hub(PersonDetector detector) {
        return new CameraHub(rig.live, rig.broadcaster, health, rig.alerts, Optional.ofNullable(detector));
    }

    @AfterEach void close() {
        rig.close();
    }

    static byte[] frame(int i) {
        return new byte[] {(byte) 0xff, (byte) 0xd8, (byte) i};
    }

    @Test void newCameraDoesNotWaitForHungOne() {
        FakePeer old = new FakePeer().hang(), fresh = new FakePeer();
        hub.attach(old, "webcam");
        long start = System.nanoTime();
        hub.attach(fresh, "video");
        assertThat(Duration.ofNanos(System.nanoTime() - start)).isLessThan(Duration.ofSeconds(1));
        assertThat(old.closeCode()).isEqualTo(4409);
        assertThat(hub.status()).isEqualTo(new CameraStatus(true, "video", false));
    }

    @Test void slowViewerSkipsFrames() {
        FakePeer source = new FakePeer(), viewer = new FakePeer().hang();
        hub.attach(source, "webcam");
        hub.watch(viewer);
        for (int i = 1; i <= 50; i++) {
            hub.frame(source, frame(i));
        }
        viewer.release();
        await().atMost(2, SECONDS).until(() -> !viewer.frames().isEmpty() && viewer.frames().getLast()[2] == 50);
        assertThat(viewer.frames()).hasSizeLessThanOrEqualTo(3);
    }

    @Test void lateViewerSeesTheLastFrame() {
        FakePeer source = new FakePeer(), viewer = new FakePeer();
        hub.attach(source, "webcam");
        hub.frame(source, frame(7));
        hub.watch(viewer);
        await().atMost(2, SECONDS).untilAsserted(() -> assertThat(viewer.frames()).containsExactly(frame(7)));
    }

    /** Người xem tới sau khi camera đã đổi nguồn không được thấy ảnh cũ. */
    @Test void framesOfAnOldSourceAreForgotten() throws Exception {
        FakePeer a = new FakePeer(), b = new FakePeer(), viewer = new FakePeer();
        hub.attach(a, "webcam");
        hub.frame(a, frame(1));
        hub.attach(b, "video");
        hub.frame(a, frame(2));
        hub.watch(viewer);
        Thread.sleep(200);
        assertThat(viewer.frames()).isEmpty();
    }

    @Test void oddDataIsSkipped() throws Exception {
        FakePeer source = new FakePeer(), viewer = new FakePeer();
        hub.attach(source, "la-lam");
        assertThat(hub.status().source()).isEqualTo("3d");
        hub.watch(viewer);
        byte[] tooBig = new byte[500_001];
        tooBig[0] = (byte) 0xff;
        tooBig[1] = (byte) 0xd8;
        for (byte[] odd : List.of(tooBig, new byte[0], new byte[] {1}, "khong phai anh".getBytes())) {
            hub.frame(source, odd);
        }
        Thread.sleep(200);
        assertThat(viewer.frames()).isEmpty();
    }

    @Test void cameraIsFreeAfterSourceGoesSilent() {
        FakePeer source = new FakePeer();
        hub.attach(source, "webcam");
        rig.clock.advance(41);
        health.beat();
        assertThat(hub.busy()).isFalse();
        assertThat(source.closeCode()).isNotNull();
    }

    @Test void cameraIsFreeAfterSourceLeavesWhileConnecting() {
        FakePeer source = new FakePeer().broken();
        hub.attach(source, "webcam");
        hub.detach(source);
        assertThat(hub.busy()).isFalse();
        assertThat(rig.pageHears("camera", 2)).extracting(d -> d.get("on").booleanValue()).containsExactly(true, false);
    }

    @Test void oldSourceLeavingDoesNotStopTheNewOne() {
        FakePeer a = new FakePeer(), b = new FakePeer();
        hub.attach(a, "webcam");
        hub.attach(b, "video");
        hub.detach(a);
        assertThat(hub.status().on()).isTrue();
        rig.clock.advance(41);              // nguồn cũ đã rời đi thì không còn bị theo dõi, nguồn mới thì còn
        health.beat();
        assertThat(hub.busy()).isFalse();
        assertThat(a.closeCode()).isEqualTo(4409);
    }

    @Test void viewerThatVanishesIsForgotten() {
        FakePeer source = new FakePeer(), viewer = new FakePeer().broken();
        hub.attach(source, "webcam");
        hub.watch(viewer);
        hub.frame(source, frame(1));
        await().atMost(2, SECONDS).until(() -> viewer.closeCode() != null);
    }

    /** Từ ảnh của nguồn tới cảnh báo có ảnh, với mô hình luôn thấy một người. */
    @Test void personInThePictureBecomesAnAlert() {
        PersonDetector always = new PersonDetector() {
            @Override public List<Box> find(byte[] jpeg) {
                return List.of(new Box(0.5, 0.5, 0.1, 0.2, 0.9));
            }

            @Override public byte[] draw(byte[] jpeg, List<Box> boxes) {
                return jpeg;
            }
        };
        hub = hub(always);
        rig.telemetry(Map.of("state", "PATROL", "alt", 10));
        FakePeer source = new FakePeer();
        hub.attach(source, "webcam");
        hub.frame(source, frame(1));
        assertThat(rig.pageHears("detection", 1).getFirst().toString()).isEqualTo("{\"boxes\":[[0.5,0.5,0.1,0.2,0.9]]}");
        assertThat(rig.pageHears("alert", 1).getFirst().get("source").asString()).isEqualTo("camera");
        assertThat(hub.status().detector()).isTrue();
        hub.detach(source);
    }
}
