package vn.nhom7.uav.store;

import com.zaxxer.hikari.HikariConfig;
import com.zaxxer.hikari.HikariDataSource;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataAccessException;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Component;
import org.sqlite.SQLiteConfig;
import org.sqlite.SQLiteDataSource;
import vn.nhom7.uav.Settings;

/** Tệp SQLite, cùng cấu trúc với máy chủ Python nên hai bản mở được dữ liệu của nhau. */
@Component
public class Database implements AutoCloseable {
    private static final Logger log = LoggerFactory.getLogger(Database.class);
    private static final String[] SCHEMA = {
        "CREATE TABLE IF NOT EXISTS current_mission(id INTEGER PRIMARY KEY, data TEXT)",
        "CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, username TEXT, expires REAL)",
        "CREATE TABLE IF NOT EXISTS password_mark (id INTEGER PRIMARY KEY, salt BLOB, mark BLOB)",
        """
        CREATE TABLE IF NOT EXISTS missions (
          id INTEGER PRIMARY KEY, name TEXT NOT NULL, alt REAL NOT NULL, points TEXT NOT NULL, created REAL)""",
        "CREATE TABLE IF NOT EXISTS flights (id INTEGER PRIMARY KEY, uav TEXT, started REAL, ended REAL)",
        """
        CREATE TABLE IF NOT EXISTS telemetry (
          flight_id INTEGER REFERENCES flights(id), ts REAL, lat REAL, lon REAL, alt REAL,
          speed REAL, battery REAL, distance REAL, state TEXT)""",
        "CREATE INDEX IF NOT EXISTS telemetry_flight ON telemetry(flight_id, ts)",
        """
        CREATE TABLE IF NOT EXISTS alerts (
          id INTEGER PRIMARY KEY, uav TEXT, ts REAL, kind TEXT, level TEXT, lat REAL, lon REAL,
          message TEXT, acked INTEGER DEFAULT 0)""",
        """
        CREATE TABLE IF NOT EXISTS commands (
          id TEXT PRIMARY KEY, uav TEXT, ts REAL, username TEXT, type TEXT, ok INTEGER, reason TEXT)""",
    };

    private final HikariDataSource source;
    private final JdbcClient jdbc;

    public Database(Settings settings) {
        try {
            Files.createDirectories(settings.snapDir());
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
        SQLiteConfig sqlite = new SQLiteConfig();
        sqlite.setJournalMode(SQLiteConfig.JournalMode.WAL);
        // Chương trình khác đang giữ tệp thì chỉ chờ chút ít: lệnh và số liệu trực tiếp không được đứng theo
        sqlite.setBusyTimeout(200);
        SQLiteDataSource file = new SQLiteDataSource(sqlite);
        file.setUrl("jdbc:sqlite:" + settings.dbPath());
        HikariConfig pool = new HikariConfig();
        pool.setDataSource(file);
        pool.setMaximumPoolSize(1);        // một kết nối, để lệnh ghi và số thứ tự vừa cấp không xen vào nhau
        pool.setMaxLifetime(0);
        source = new HikariDataSource(pool);
        jdbc = JdbcClient.create(source);
        createTables();
    }

    private void createTables() {
        for (String sql : SCHEMA) {
            jdbc.sql(sql).update();
        }
        // Cột thêm từ khi có camera. Cơ sở dữ liệu tạo trước đó thì bổ sung
        if (!jdbc.sql("SELECT name FROM pragma_table_info('alerts')").query(String.class).list().contains("source")) {
            jdbc.sql("ALTER TABLE alerts ADD COLUMN source TEXT").update();
            jdbc.sql("ALTER TABLE alerts ADD COLUMN snapshot TEXT").update();
        }
    }

    public JdbcClient jdbc() {
        return jdbc;
    }

    /** Không ghi được cơ sở dữ liệu thì chỉ mất phần lưu trữ, lệnh và số liệu trực tiếp vẫn phải đi tiếp. */
    public boolean bestEffort(String what, Runnable write) {
        try {
            write.run();
            return true;
        } catch (DataAccessException e) {
            log.warn("Không ghi được {}: {}", what, e.getMostSpecificCause().toString());
            return false;
        }
    }

    @Override
    public void close() {
        source.close();
    }
}
