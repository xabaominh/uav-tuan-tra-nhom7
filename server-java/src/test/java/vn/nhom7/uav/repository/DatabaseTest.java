package vn.nhom7.uav.repository;

import static org.assertj.core.api.Assertions.assertThat;

import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.Statement;
import java.time.Duration;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import vn.nhom7.uav.TestSettings;

class DatabaseTest {
    @TempDir Path dir;

    static Connection other(Path file) throws Exception {
        return DriverManager.getConnection("jdbc:sqlite:" + file);
    }

    /** Tệp do bản máy chủ trước khi có camera tạo ra: bảng alerts chưa có cột source và snapshot. */
    @Test void opensDatabaseWithoutSourceColumn() throws Exception {
        try (Connection c = other(dir.resolve("uav.db")); Statement s = c.createStatement()) {
            s.execute("CREATE TABLE alerts (id INTEGER PRIMARY KEY, uav TEXT, ts REAL, kind TEXT, level TEXT,"
                    + " lat REAL, lon REAL, message TEXT, acked INTEGER DEFAULT 0)");
            s.execute("INSERT INTO alerts VALUES (1, 'thu', 1000.5, 'CRASH', 'critical', 21, 105, 'cũ', 1)");
        }
        for (int i = 0; i < 2; i++) {           // mở lần hai không được thêm cột lần nữa
            try (Database db = new Database(TestSettings.in(dir))) {
                var row = db.jdbc().sql("SELECT * FROM alerts").query().singleRow();
                assertThat(row).containsEntry("message", "cũ").containsEntry("source", null).containsEntry("snapshot", null);
            }
        }
    }

    @Test void databaseInFolderWithVietnameseName() throws Exception {
        Path folder = Files.createDirectory(dir.resolve("Đồ án UAV"));
        try (Database db = new Database(TestSettings.in(folder))) {
            assertThat(db.jdbc().sql("SELECT COUNT(*) FROM missions").query(Integer.class).single()).isZero();
            assertThat(db.jdbc().sql("PRAGMA journal_mode").query(String.class).single()).isEqualTo("wal");
        }
        assertThat(folder.resolve("uav.db")).exists();
        assertThat(folder.resolve("anh-canh-bao")).isDirectory();
    }

    @Test void busyDatabaseGivesUpQuickly() throws Exception {
        try (Database db = new Database(TestSettings.in(dir));
             Connection c = other(dir.resolve("uav.db")); Statement s = c.createStatement()) {
            Runnable write = () -> db.jdbc().sql("INSERT INTO flights(uav, started) VALUES ('thu', 1)").update();
            s.execute("BEGIN IMMEDIATE");
            long start = System.nanoTime();
            assertThat(BestEffort.write("thử", write)).isFalse();
            assertThat(Duration.ofNanos(System.nanoTime() - start)).isLessThan(Duration.ofSeconds(1));
            s.execute("ROLLBACK");
            assertThat(BestEffort.write("thử", write)).isTrue();
        }
    }
}
