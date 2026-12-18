/// <reference types="@electron-forge/plugin-vite/forge-vite-env" />

interface Window {
  freesky: import('./shared/ipc').FreeSkyApi;
}

declare module '*.css';
declare module '*.svg' {
  const url: string;
  export default url;
}
