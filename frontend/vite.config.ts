import {defineConfig,loadEnv} from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
export default defineConfig(({mode})=>{const env=loadEnv(mode,'.','INTERNRADAR_');const target=env.INTERNRADAR_API_TARGET||'http://127.0.0.1:8000';return {plugins:[react(),tailwindcss()],build:{rollupOptions:{output:{manualChunks:{charts:['recharts'],motion:['framer-motion']}}}},server:{host:'127.0.0.1',port:5173,strictPort:true,proxy:{'/api':target,'/ws':{target:target.replace('http','ws'),ws:true}}}}});
