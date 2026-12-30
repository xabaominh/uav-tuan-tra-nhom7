package vn.nhom7.uav.camera;

import static java.util.concurrent.TimeUnit.SECONDS;
import static org.assertj.core.api.Assertions.assertThat;
import static org.awaitility.Awaitility.await;

import java.io.IOException;
import java.time.Duration;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Consumer;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;

class DetectionLoopTest {
    final List<byte[]> persons = new CopyOnWriteArrayList<>();
    final List<List<Box>> shown = new CopyOnWriteArrayList<>();
    final AtomicInteger looked = new AtomicInteger();
    DetectionLoop loop;

    /** Mỗi số là điểm của người thấy trong một ảnh, 0 là không thấy ai, số âm là ảnh hỏng. Hết số thì hết ảnh mới. */
    void play(Consumer<byte[]> onPerson, double... scores) {
        byte[] last = new byte[0];
        loop = new DetectionLoop(() -> looked.get() < scores.length ? new byte[1] : last, new PersonDetector() {
            @Override public List<Box> find(byte[] jpeg) throws IOException {
                double score = jpeg == last ? 0 : scores[looked.getAndIncrement()];
                if (score < 0) {
                    throw new IOException("ảnh hỏng");
                }
                return score == 0 ? List.of() : List.of(new Box(0, 0, 1, 1, score));
            }

            @Override public byte[] draw(byte[] jpeg, List<Box> boxes) {
                return jpeg;
            }
        }, shown::add, onPerson);
        loop.start();
        await().atMost(5, SECONDS).until(() -> looked.get() == scores.length);
        await().pollDelay(Duration.ofMillis(300)).until(() -> true);
    }

    @AfterEach void stop() {
        loop.stop();
    }

    @Test void oneClearSightingReports() {
        play(persons::add, 0.75);
        assertThat(persons).hasSize(1);
    }

    @Test void oneFaintSightingDoesNot() {
        play(persons::add, 0.74, 0, 0.74);
        assertThat(persons).isEmpty();
    }

    @Test void faintSightingNeedsThreeOfFour() {
        play(persons::add, 0.5, 0, 0.5, 0.5);
        assertThat(persons).hasSize(1);
    }

    @Test void detectionSurvivesAFailedAlert() {
        AtomicInteger calls = new AtomicInteger();
        play(jpeg -> {
            if (calls.incrementAndGet() == 1) {
                throw new IllegalStateException("ổ đĩa đầy");
            }
        }, 0.9, 0.9, 0.9);
        assertThat(calls).hasValue(3);
    }

    /** Máy chủ Linux thiếu phông chữ thì không vẽ được khung, nhưng vẫn phải báo có người. */
    @Test void personIsReportedEvenWhenTheBoxCannotBeDrawn() {
        byte[] jpeg = new byte[1];
        loop = new DetectionLoop(() -> jpeg, new PersonDetector() {
            @Override public List<Box> find(byte[] picture) {
                return List.of(new Box(0, 0, 1, 1, 0.9));
            }

            @Override public byte[] draw(byte[] picture, List<Box> boxes) {
                throw new InternalError("thiếu phông chữ");
            }
        }, shown::add, persons::add);
        loop.start();
        await().atMost(2, SECONDS).untilAsserted(() -> assertThat(persons).containsExactly(jpeg));
    }

    @Test void detectionSurvivesABrokenPicture() {
        play(persons::add, -1, 0.9);
        assertThat(persons).hasSize(1);
    }

    /** Khung phải biến mất khi người đi khỏi, và không phát tin khi vẫn không có ai. */
    @Test void boxesAreClearedOnce() {
        play(persons::add, 0, 0.5, 0, 0);
        assertThat(shown).extracting(List::size).containsExactly(1, 0);
    }

    @Test void samePictureIsNotLookedAtTwice() {
        byte[] still = new byte[1];
        loop = new DetectionLoop(() -> still, new PersonDetector() {
            @Override public List<Box> find(byte[] jpeg) {
                looked.incrementAndGet();
                return List.of();
            }

            @Override public byte[] draw(byte[] jpeg, List<Box> boxes) {
                return jpeg;
            }
        }, shown::add, persons::add);
        loop.start();
        await().pollDelay(Duration.ofMillis(500)).until(() -> true);
        assertThat(looked).hasValue(1);
    }
}
