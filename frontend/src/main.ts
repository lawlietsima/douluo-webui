import { createApp } from 'vue'
import { createPinia } from 'pinia'
import './styles/ios-theme.css'
import App from './App.vue'

const savedTheme = localStorage.getItem('douluo_theme') || 'light'
document.documentElement.dataset.theme = savedTheme

const app = createApp(App)
app.use(createPinia())
app.mount('#app')
