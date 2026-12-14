/**
 * Health check endpoint for the frontend container.
 * Used by Docker health checks and monitoring systems.
 * 
 * Returns:
 * - 200 OK with status info when healthy
 * - 503 Service Unavailable if there are issues
 */
export default defineEventHandler(async (event) => {
  const startTime = Date.now()
  
  try {
    // Basic health check - app is running and can handle requests
    const health = {
      status: 'healthy',
      timestamp: new Date().toISOString(),
      uptime: process.uptime(),
      service: 'hoppybrew-frontend',
      version: process.env.npm_package_version || '1.0.0',
      environment: process.env.NODE_ENV || 'development',
      responseTime: 0, // Will be updated below
    }
    
    health.responseTime = Date.now() - startTime
    
    return health
  } catch (error) {
    // Return 503 if health check fails
    setResponseStatus(event, 503)
    return {
      status: 'unhealthy',
      timestamp: new Date().toISOString(),
      error: error instanceof Error ? error.message : 'Unknown error',
      service: 'hoppybrew-frontend',
    }
  }
})
