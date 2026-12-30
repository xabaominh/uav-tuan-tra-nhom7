package vn.nhom7.uav.camera;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.assertj.core.api.Assertions.within;
import static org.junit.jupiter.api.Assumptions.assumeFalse;

import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.List;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class OnnxPersonDetectorTest {
    static final Path MODEL = Path.of("../server/mo_hinh/yolox_tiny.onnx");
    static PersonDetector detector;

    @BeforeAll static void load() {
        assumeFalse(CppRuntime.isTooOld(), "JDK này kèm thư viện C++ quá cũ cho ONNX Runtime");
        detector = OnnxPersonDetector.tryLoad(MODEL).orElseThrow();
    }

    static byte[] picture(String name) throws IOException {
        return Files.readAllBytes(Path.of("../tests/anh", name));
    }

    static double iou(Box a, Box b) {
        double w = Math.min(a.x() + a.width(), b.x() + b.width()) - Math.max(a.x(), b.x());
        double h = Math.min(a.y() + a.height(), b.y() + b.height()) - Math.max(a.y(), b.y());
        double both = Math.max(0, w) * Math.max(0, h);
        return both / (a.width() * a.height() + b.width() * b.height() - both);
    }

    @Test void findsTheSamePersonAsPython() throws IOException {
        List<Box> boxes = detector.find(picture("nguoi.jpg"));
        assertThat(boxes).hasSize(1);
        assertThat(iou(boxes.getFirst(), new Box(0.4443, 0.5313, 0.1306, 0.2372, 0))).isGreaterThan(0.9);
        assertThat(boxes.getFirst().score()).isCloseTo(0.9001, within(0.03));
    }

    @Test void emptySceneHasNoPerson() throws IOException {
        assertThat(detector.find(picture("khong-nguoi.jpg"))).isEmpty();
    }

    @Test void missingModelTurnsDetectionOff() {
        assertThat(OnnxPersonDetector.tryLoad(Path.of("khong-co.onnx"))).isEmpty();
    }

    @Test void brokenModelTurnsDetectionOff(@TempDir Path dir) throws IOException {
        assertThat(OnnxPersonDetector.tryLoad(Files.write(dir.resolve("hong.onnx"), new byte[] {1, 2, 3}))).isEmpty();
    }

    /** Dự án có thể nằm trong thư mục như D:/Đồ án/uav. */
    @Test void modelInFolderWithVietnameseName(@TempDir Path dir) throws IOException {
        Path model = Files.createDirectory(dir.resolve("Đồ án UAV")).resolve("yolox_tiny.onnx");
        Files.copy(MODEL, model);
        assertThat(OnnxPersonDetector.tryLoad(model)).isPresent();
    }

    @Test void brokenPictureIsAnError() {
        assertThatThrownBy(() -> detector.find(new byte[] {(byte) 0xff, (byte) 0xd8, 0})).isInstanceOf(IOException.class);
    }

    /** Camera hồng ngoại gửi ảnh xám. */
    @Test void grayAndTinyPicturesAreAccepted() throws IOException {
        for (int[] size : new int[][] {{640, 480}, {1, 1}, {1000, 2}}) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            ImageIO.write(new BufferedImage(size[0], size[1], BufferedImage.TYPE_BYTE_GRAY), "jpg", out);
            assertThat(detector.find(out.toByteArray())).isEmpty();
        }
    }

    @Test void drawnPictureHasARedBoxAndTheSameSize() throws IOException {
        byte[] jpeg = picture("nguoi.jpg");
        BufferedImage before = ImageIO.read(new ByteArrayInputStream(jpeg));
        BufferedImage after = ImageIO.read(new ByteArrayInputStream(detector.draw(jpeg, List.of(new Box(0.25, 0.25, 0.5, 0.5, 0.9)))));
        assertThat(after.getWidth()).isEqualTo(before.getWidth());
        assertThat(after.getHeight()).isEqualTo(before.getHeight());
        int edge = after.getRGB(after.getWidth() / 4, after.getHeight() / 2);
        assertThat(edge >> 16 & 0xff).isGreaterThan(150);
        assertThat(edge >> 8 & 0xff).isLessThan(110);
    }

    interface Work {
        void run() throws IOException;
    }

    /** Trung vị của 30 lần, sau 10 lần cho Java nóng máy. */
    static long median(Work work) throws IOException {
        long[] took = new long[40];
        for (int i = 0; i < took.length; i++) {
            long start = System.nanoTime();
            work.run();
            took[i] = System.nanoTime() - start;
        }
        long[] warm = Arrays.copyOfRange(took, 10, took.length);
        Arrays.sort(warm);
        return warm[warm.length / 2];
    }

    /**
     * NFR-HN-05. Thời gian chạy mô hình tùy máy và tùy lúc máy bận, giống hệt bản Python, nên chỉ kiểm phần của Java:
     * giải nén, đổi cỡ và đọc kết quả không được đáng kể so với mô hình.
     */
    @Test void javaAddsLittleToTheModelTime() throws IOException {
        byte[] jpeg = picture("nguoi.jpg");
        float[] input = new float[3 * 416 * 416];
        long model = median(() -> ((OnnxPersonDetector) detector).run(input)), all = median(() -> detector.find(jpeg));
        System.out.println("Nhan dien mot anh: " + all / 1_000_000 + " ms, rieng mo hinh " + model / 1_000_000 + " ms");
        assertThat(all).isLessThan(model * 3 / 2);
    }
}
