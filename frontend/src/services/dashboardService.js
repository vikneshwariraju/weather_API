import api from "./api";

// Check backend status
export const checkBackend = async () => {
    const response = await api.get("/");
    return response.data;
};

// Get available cities
export const getCities = async () => {
    const response = await api.get("/api/v1/cities");
    return response.data;
};