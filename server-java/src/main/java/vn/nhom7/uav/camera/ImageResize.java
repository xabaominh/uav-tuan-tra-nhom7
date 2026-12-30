package vn.nhom7.uav.camera;

import java.util.Arrays;

/** Đổi cỡ ảnh bằng bộ lọc tam giác như Pillow. Graphics2D không lọc khi thu nhỏ nên mô hình sẽ cho kết quả khác. */
final class ImageResize {
    private ImageResize() {}

    static byte[] bilinear(byte[] pixels, int width, int height, int channels, int newWidth, int newHeight) {
        // Ngang trước, dọc sau. Chiều dọc coi mỗi hàng là một "điểm" có rất nhiều kênh
        byte[] wide = resample(pixels, height, width, channels, newWidth);
        return resample(wide, 1, height, newWidth * channels, newHeight);
    }

    /** Đổi từ size thành newSize điểm trong mỗi dòng, mỗi điểm có channels số đứng cạnh nhau. */
    private static byte[] resample(byte[] in, int lines, int size, int channels, int newSize) {
        double scale = (double) size / newSize;
        double radius = Math.max(1, scale);
        byte[] out = new byte[lines * newSize * channels];
        float[] sum = new float[channels];
        for (int i = 0; i < newSize; i++) {
            double center = (i + 0.5) * scale;
            int from = Math.max(0, (int) (center - radius + 0.5));
            int to = Math.min(size, (int) (center + radius + 0.5));
            float[] weights = new float[to - from];
            double total = 0;
            for (int x = from; x < to; x++) {
                double w = Math.max(0, 1 - Math.abs(x + 0.5 - center) / radius);
                weights[x - from] = (float) w;
                total += w;
            }
            for (int line = 0; line < lines; line++) {
                Arrays.fill(sum, 0.5f);           // cộng nửa đơn vị để lúc cắt phần lẻ thành làm tròn
                for (int x = from; x < to; x++) {
                    float w = (float) (weights[x - from] / total);
                    int at = (line * size + x) * channels;
                    for (int c = 0; c < channels; c++) {
                        sum[c] += (in[at + c] & 0xff) * w;
                    }
                }
                int at = (line * newSize + i) * channels;
                for (int c = 0; c < channels; c++) {
                    out[at + c] = (byte) Math.min(255, (int) sum[c]);
                }
            }
        }
        return out;
    }
}
