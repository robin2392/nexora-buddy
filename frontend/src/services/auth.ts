import { api } from './api'
import type { User } from '../types'

export const authApi = {
  login: (email: string, password: string) => api.post<User>('/api/auth/login', { email, password }),
  logout: () => api.post<void>('/api/auth/logout'),
  me: () => api.get<User>('/api/auth/me'),
}
