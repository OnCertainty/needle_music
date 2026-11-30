import { defineConfig } from 'vite';

// 개인 기록 API(backend/, Django)를 같은 출처로 쓰기 위해 /api 를 개발 서버로 넘긴다.
// changeOrigin:false — Host 헤더를 개발 서버 주소(예: 127.0.0.1:5174) 그대로 보내야
// Django의 CSRF 출처 검사(Origin = Host)가 포트에 상관없이 통과한다.
export default defineConfig({
  server: { proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false } } },
});
