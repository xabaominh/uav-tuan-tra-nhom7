package vn.nhom7.uav.camera;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;

/**
 * Trên Windows, ONNX Runtime cần thư viện C++ msvcp140.dll từ bản 14.40. Vài bộ JDK (như Oracle 23.0.2) mang theo bản cũ
 * và đã nạp nó trước khi mã Java chạy. Khi đó mở mô hình sẽ làm sập cả máy chủ, không có ngoại lệ nào để bắt,
 * nên phải kiểm trước.
 */
final class CppRuntime {
    private static final int NEEDED = 14 << 16 | 40;
    private static final int SIGNATURE = 0xFEEF04BD;        // mở đầu phần ghi phiên bản trong mọi DLL
    private static final int VERSION_AT = 8;

    private CppRuntime() {}

    static boolean isTooOld() {
        return System.getProperty("os.name").startsWith("Windows")
                && isTooOld(Path.of(System.getProperty("java.home"), "bin", "msvcp140.dll"));
    }

    static boolean isTooOld(Path dll) {
        if (!Files.exists(dll)) {
            return false;               // JDK không mang theo thì dùng bản của Windows
        }
        try {
            ByteBuffer bytes = ByteBuffer.wrap(Files.readAllBytes(dll)).order(ByteOrder.LITTLE_ENDIAN);
            for (int at = 0; at + VERSION_AT + 4 <= bytes.limit(); at += 4) {
                if (bytes.getInt(at) == SIGNATURE) {
                    return bytes.getInt(at + VERSION_AT) < NEEDED;
                }
            }
        } catch (IOException e) {
            // không đọc được thì coi như cũ
        }
        return true;
    }
}
