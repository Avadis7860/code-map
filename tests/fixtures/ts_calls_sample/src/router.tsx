import { createRoute } from '@tanstack/react-router'
import { Home } from './pages/Home'

// entry point route (tanstack) : path + component → opération `route /home`
export const homeRoute = createRoute({ path: '/home', component: Home })
