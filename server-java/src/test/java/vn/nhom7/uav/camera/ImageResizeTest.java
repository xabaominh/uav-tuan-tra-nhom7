package vn.nhom7.uav.camera;

import static org.assertj.core.api.Assertions.assertThat;
import static vn.nhom7.uav.camera.ImageResize.bilinear;

import org.junit.jupiter.api.Test;

class ImageResizeTest {
    static byte[] row(int... values) {
        byte[] row = new byte[values.length];
        for (int i = 0; i < values.length; i++) {
            row[i] = (byte) values[i];
        }
        return row;
    }

    static void near(byte[] actual, int... expected) {
        assertThat(actual).hasSameSizeAs(expected);
        for (int i = 0; i < expected.length; i++) {
            assertThat(Math.abs((actual[i] & 0xff) - expected[i])).as("điểm %d là %d", i, actual[i] & 0xff).isLessThanOrEqualTo(1);
        }
    }

    /** Số chuẩn đo từ Pillow, thư viện của bản Python, để hai bản nhìn cùng một ảnh. */
    @Test void sameNumbersAsPillow() {
        near(bilinear(row(0, 100, 200, 50, 250, 10), 6, 1, 1, 4, 1), 38, 150, 133, 100);
        near(bilinear(row(0, 100, 200, 50, 250, 10), 6, 1, 1, 3, 1), 71, 138, 119);
        near(bilinear(row(0, 100, 200), 3, 1, 1, 6, 1), 0, 25, 75, 125, 175, 200);
    }

    @Test void columnsAndChannelsAreIndependent() {
        near(bilinear(row(0, 100, 200, 50, 250, 10), 1, 6, 1, 1, 3), 71, 138, 119);
        near(bilinear(row(0, 9, 100, 9, 200, 9, 50, 9, 250, 9, 10, 9), 6, 1, 2, 3, 1), 71, 9, 138, 9, 119, 9);
    }
}
