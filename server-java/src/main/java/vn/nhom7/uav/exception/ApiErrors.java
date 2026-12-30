package vn.nhom7.uav.exception;

import java.util.Map;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.context.request.WebRequest;
import org.springframework.web.servlet.mvc.method.annotation.ResponseEntityExceptionHandler;

/** Mọi lỗi đều có dạng {"detail": "..."} như API-APP.md. */
@RestControllerAdvice
class ApiErrors extends ResponseEntityExceptionHandler {
    private static ResponseEntity<Object> answer(HttpStatusCode status, HttpHeaders headers, String detail) {
        return ResponseEntity.status(status).headers(headers).body(Map.of("detail", detail));
    }

    @ExceptionHandler
    ResponseEntity<Object> known(ApiException e) {
        return answer(HttpStatusCode.valueOf(e.status()), new HttpHeaders(), e.getMessage());
    }

    /** Lỗi do Spring phát hiện: thân không đọc được, thiếu trường, sai kiểu, đường dẫn không có. */
    @Override
    protected ResponseEntity<Object> handleExceptionInternal(
            Exception e, Object body, HttpHeaders headers, HttpStatusCode status, WebRequest request) {
        return switch (status.value()) {
            case 400, 415 -> answer(HttpStatus.UNPROCESSABLE_CONTENT, headers, "Dữ liệu gửi lên không hợp lệ");
            default -> answer(status, headers, HttpStatus.valueOf(status.value()).getReasonPhrase());
        };
    }
}
