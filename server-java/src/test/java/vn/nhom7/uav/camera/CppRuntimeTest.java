package vn.nhom7.uav.camera;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class CppRuntimeTest {
    @TempDir Path dir;

    /** Tệp chỉ có phần ghi phiên bản, đúng cách Windows đặt trong mọi DLL. */
    Path dll(int major, int minor) throws IOException {
        byte[] bytes = ByteBuffer.allocate(200).order(ByteOrder.LITTLE_ENDIAN)
                .putInt(100, 0xFEEF04BD).putInt(104, 0x10000).putInt(108, major << 16 | minor).array();
        return Files.write(dir.resolve("msvcp140.dll"), bytes);
    }

    @Test void oldRuntimeOfTheJdkIsRefused() throws IOException {
        assertThat(CppRuntime.isTooOld(dll(14, 36))).isTrue();
        assertThat(CppRuntime.isTooOld(dll(14, 39))).isTrue();
    }

    @Test void newRuntimeIsAccepted() throws IOException {
        assertThat(CppRuntime.isTooOld(dll(14, 40))).isFalse();
        assertThat(CppRuntime.isTooOld(dll(15, 0))).isFalse();
    }

    /** Không biết phiên bản thì coi như cũ: mất nhận diện còn hơn sập cả máy chủ. */
    @Test void unreadableRuntimeIsRefused() throws IOException {
        assertThat(CppRuntime.isTooOld(Files.write(dir.resolve("la.dll"), new byte[50]))).isTrue();
    }

    @Test void jdkWithoutItsOwnRuntimeIsAccepted() {
        assertThat(CppRuntime.isTooOld(dir.resolve("khong-co.dll"))).isFalse();
    }
}
