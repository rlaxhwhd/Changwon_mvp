import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import { loadMember } from './auth'
import './index.css'

void loadMember()
createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
