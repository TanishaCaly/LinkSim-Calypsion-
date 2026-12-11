import api, { setToken, clearToken } from './client'

export interface LoginResponse {
  token: string
  username: string
  user_id: number
}

export interface MessageResponse {
  status: string
  message: string
}

export const authApi = {
  // Email is the primary login, but a username also works — sent as identifier.
  login: (identifier: string, password: string) =>
    api.post<LoginResponse>('/auth/login', { identifier, password }).then((r) => {
      setToken(r.data.token)
      return r.data
    }),

  // Signup no longer logs the user in — the account must verify its email
  // first (see the verify-email flow below). Username is optional. Returns a
  // confirmation message.
  signup: (email: string, password: string, username?: string) =>
    api.post<MessageResponse>('/auth/signup', { email, password, username: username || null }).then((r) => r.data),

  verifyEmail: (token: string) =>
    api.post<MessageResponse>('/auth/verify-email', { token }).then((r) => r.data),

  resendVerification: (identifier: string) =>
    api.post<MessageResponse>('/auth/resend-verification', { identifier }).then((r) => r.data),

  forgotPassword: (email: string) =>
    api.post<MessageResponse>('/auth/forgot-password', { email }).then((r) => r.data),

  resetPassword: (token: string, password: string) =>
    api.post<MessageResponse>('/auth/reset-password', { token, password }).then((r) => r.data),

  // Tester build only (the server answers 404 in development): sign in
  // without the login screen.
  auto: () =>
    api.post<LoginResponse>('/auth/auto').then((r) => {
      setToken(r.data.token)
      return r.data
    }),

  logout: () =>
    api.post('/auth/logout').finally(() => clearToken()),
}
