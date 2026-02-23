/** Consistent response envelope from the backend. */
export interface ApiResponse<T> {
  request_id: string;
  timestamp: string;
  data: T | null;
  error: ApiError | null;
}

export interface ApiError {
  code: string;
  message: string;
  details?: Record<string, unknown>;
}
