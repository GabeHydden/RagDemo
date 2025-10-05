import axios from 'axios';

// Create axios instance with default config
// No need for baseURL since Vite proxy handles /api routes
const api = axios.create({
  headers: {
    'Content-Type': 'application/json',
  },
  // Follow redirects and preserve headers
  maxRedirects: 5,
  validateStatus: function (status) {
    // Don't reject on redirects
    return status >= 200 && status < 400;
  },
});

// Add auth token to requests if available
api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('access_token');
    console.log('API Request:', config.method?.toUpperCase(), config.url, 'Token:', token ? 'exists' : 'missing');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// Handle auth errors
api.interceptors.response.use(
  (response) => response,
  (error) => {
    console.error('API Error:', error.response?.status, error.response?.data);
    
    if (error.response?.status === 401) {
      // Only redirect if we're not already on the login page
      const currentPath = window.location.pathname;
      if (currentPath !== '/login' && currentPath !== '/signup') {
        // Clear token and redirect to login
        localStorage.removeItem('access_token');
        localStorage.removeItem('refresh_token');
        window.location.href = '/login';
      }
    }
    return Promise.reject(error);
  }
);

export default api;