package vn.nhom7.uav.camera;

import ai.onnxruntime.OnnxTensor;
import ai.onnxruntime.OrtEnvironment;
import ai.onnxruntime.OrtException;
import ai.onnxruntime.OrtSession;
import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.Graphics2D;
import java.awt.image.BufferedImage;
import java.awt.image.DataBufferByte;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.FloatBuffer;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import javax.imageio.IIOImage;
import javax.imageio.ImageIO;
import javax.imageio.ImageWriteParam;
import javax.imageio.ImageWriter;
import javax.imageio.stream.MemoryCacheImageOutputStream;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * YOLOX-Tiny (Apache-2.0) chạy trên CPU qua ONNX Runtime.
 * Mô hình huấn luyện sẵn trên COCO, tải từ github.com/Megvii-BaseDetection/YOLOX (bản 0.1.1rc0).
 */
class OnnxPersonDetector implements PersonDetector {
    private static final Logger log = LoggerFactory.getLogger(OnnxPersonDetector.class);
    private static final int SIDE = 416;            // cạnh ảnh vuông đưa vào mô hình
    private static final int FIELDS = 85;           // mỗi ô: x, y, rộng, cao, có vật hay không, rồi điểm của 80 lớp
    private static final int[] STRIDES = {8, 16, 32};
    private static final double MIN_SCORE = 0.4;
    private static final double SAME_PERSON = 0.45; // hai khung chồng nhau quá mức này thì coi là một người
    private static final int THREADS = 2;
    private static final Color RED = new Color(220, 30, 30);

    /** Khung tính theo điểm ảnh của ảnh vuông. */
    private record Found(double x1, double y1, double x2, double y2, double score) {
        double overlap(Found o) {
            double both = Math.max(0, Math.min(x2, o.x2) - Math.max(x1, o.x1)) * Math.max(0, Math.min(y2, o.y2) - Math.max(y1, o.y1));
            return both / (area() + o.area() - both);
        }

        double area() {
            return (x2 - x1) * (y2 - y1);
        }
    }

    private final OrtEnvironment env = OrtEnvironment.getEnvironment();
    private final OrtSession session;

    private OnnxPersonDetector(byte[] model) throws OrtException {
        try (OrtSession.SessionOptions options = new OrtSession.SessionOptions()) {
            options.setIntraOpNumThreads(THREADS);
            session = env.createSession(model, options);
        }
    }

    /** Thiếu mô hình hoặc máy không chạy được thì trả về trống: camera vẫn chạy, chỉ không nhận diện. */
    static Optional<PersonDetector> tryLoad(Path model) {
        if (CppRuntime.isTooOld()) {
            log.warn("Không bật được nhận diện người: Java ở {} kèm thư viện C++ quá cũ. Hãy chạy bằng JDK mới hơn.",
                    System.getProperty("java.home"));
            return Optional.empty();
        }
        try {
            return Optional.of(new OnnxPersonDetector(Files.readAllBytes(model)));     // đọc sẵn vì đường dẫn có thể có dấu
        } catch (IOException | OrtException | RuntimeException | LinkageError e) {
            log.warn("Không bật được nhận diện người: {}", e.toString());
            return Optional.empty();
        }
    }

    @Override
    public List<Box> find(byte[] jpeg) throws IOException {
        BufferedImage image = decode(jpeg);
        double scale = (double) SIDE / Math.max(image.getWidth(), image.getHeight());
        int w = Math.max(1, (int) Math.rint(image.getWidth() * scale)), h = Math.max(1, (int) Math.rint(image.getHeight() * scale));
        byte[] bgr = ImageResize.bilinear(((DataBufferByte) image.getRaster().getDataBuffer()).getData(),
                image.getWidth(), image.getHeight(), 3, w, h);
        float[] input = new float[3 * SIDE * SIDE];
        Arrays.fill(input, 114);
        for (int c = 0; c < 3; c++) {
            for (int y = 0; y < h; y++) {
                for (int x = 0; x < w; x++) {
                    input[(c * SIDE + y) * SIDE + x] = bgr[(y * w + x) * 3 + c] & 0xff;
                }
            }
        }
        List<Box> boxes = new ArrayList<>();
        for (Found f : withoutDuplicates(read(run(input)))) {
            double x1 = clip(f.x1 / w), y1 = clip(f.y1 / h);
            boxes.add(new Box(round(x1), round(y1), round(clip(f.x2 / w) - x1), round(clip(f.y2 / h) - y1), round(f.score)));
        }
        return boxes;
    }

    /** Mọi ảnh, kể cả ảnh xám, đều thành 3 byte mỗi điểm theo thứ tự BGR mà mô hình cần. */
    private static BufferedImage decode(byte[] jpeg) throws IOException {
        BufferedImage image = ImageIO.read(new ByteArrayInputStream(jpeg));
        if (image == null) {
            throw new IOException("không phải ảnh");
        }
        if (image.getType() == BufferedImage.TYPE_3BYTE_BGR) {
            return image;
        }
        BufferedImage bgr = new BufferedImage(image.getWidth(), image.getHeight(), BufferedImage.TYPE_3BYTE_BGR);
        Graphics2D g = bgr.createGraphics();
        g.drawImage(image, 0, 0, null);
        g.dispose();
        return bgr;
    }

    FloatBuffer run(float[] input) throws IOException {
        try (OnnxTensor tensor = OnnxTensor.createTensor(env, FloatBuffer.wrap(input), new long[] {1, 3, SIDE, SIDE});
             OrtSession.Result result = session.run(Map.of("images", tensor))) {
            return ((OnnxTensor) result.get(0)).getFloatBuffer();
        } catch (OrtException e) {
            throw new IOException(e);
        }
    }

    /** Mô hình trả về vị trí tính theo ô lưới, các ô bước 8 trước rồi tới 16 và 32, x chạy trước. */
    private static List<Found> read(FloatBuffer out) {
        List<Found> found = new ArrayList<>();
        int at = 0;
        for (int stride : STRIDES) {
            for (int cell = 0, side = SIDE / stride; cell < side * side; cell++, at += FIELDS) {
                double score = out.get(at + 4) * out.get(at + 5);       // lớp 0 của COCO là người
                if (score > MIN_SCORE && personIsBest(out, at + 5)) {
                    double x = (out.get(at) + cell % side) * stride, y = (out.get(at + 1) + cell / side) * stride;
                    double halfWidth = Math.exp(out.get(at + 2)) * stride / 2, halfHeight = Math.exp(out.get(at + 3)) * stride / 2;
                    found.add(new Found(x - halfWidth, y - halfHeight, x + halfWidth, y + halfHeight, score));
                }
            }
        }
        return found;
    }

    private static boolean personIsBest(FloatBuffer out, int classes) {
        for (int c = 1; c < FIELDS - 5; c++) {
            if (out.get(classes + c) > out.get(classes)) {
                return false;
            }
        }
        return true;
    }

    /** Giữ khung điểm cao nhất trong mỗi nhóm khung chồng nhau. */
    private static List<Found> withoutDuplicates(List<Found> found) {
        found.sort(Comparator.comparingDouble(Found::score).reversed());
        List<Found> kept = new ArrayList<>();
        for (Found f : found) {
            if (kept.stream().allMatch(k -> k.overlap(f) < SAME_PERSON)) {
                kept.add(f);
            }
        }
        return kept;
    }

    private static double clip(double v) {
        return Math.clamp(v, 0.0, 1.0);
    }

    private static double round(double v) {
        return Math.round(v * 10_000) / 10_000.0;
    }

    @Override
    public byte[] draw(byte[] jpeg, List<Box> boxes) throws IOException {
        BufferedImage image = decode(jpeg);
        int width = image.getWidth(), height = image.getHeight();
        Graphics2D g = image.createGraphics();
        g.setColor(RED);
        g.setStroke(new BasicStroke(3));
        for (Box b : boxes) {
            int x = (int) (b.x() * width), y = (int) (b.y() * height);
            g.drawRect(x, y, (int) (b.width() * width), (int) (b.height() * height));
            g.drawString(Math.round(b.score() * 100) + "%", x, Math.max(12, y - 4));
        }
        g.dispose();
        ImageWriter writer = ImageIO.getImageWritersByFormatName("jpeg").next();
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        try (MemoryCacheImageOutputStream out = new MemoryCacheImageOutputStream(bytes)) {
            ImageWriteParam param = writer.getDefaultWriteParam();
            param.setCompressionMode(ImageWriteParam.MODE_EXPLICIT);
            param.setCompressionQuality(0.85f);
            writer.setOutput(out);
            writer.write(null, new IIOImage(image, null, null), param);
        } finally {
            writer.dispose();
        }
        return bytes.toByteArray();
    }
}
