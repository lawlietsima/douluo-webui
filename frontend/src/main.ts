import { createApp } from 'vue'
import { createPinia } from 'pinia'
import './styles/ios-theme.css'
import App from './App.vue'

const savedTheme = localStorage.getItem('douluo_theme') || 'dark'
document.documentElement.dataset.theme = savedTheme
const schemeMeta = document.querySelector('meta[name="color-scheme"]')
if (schemeMeta) {
  schemeMeta.setAttribute('content', savedTheme === 'light' ? 'light' : 'dark')
}

const app = createApp(App)
app.use(createPinia())
app.mount('#app')
