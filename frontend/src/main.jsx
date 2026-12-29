import { createRoot } from 'react-dom/client'
import '@fontsource-variable/archivo/wdth.css'
import './styles.css'
import App from './App.jsx'
import Guard from './Guard.jsx'

createRoot(document.getElementById('root')).render(<Guard what="The page"><App /></Guard>)
