import { useEffect, useState } from "react";
import {
    checkBackend,
    getCities
} from "./services/dashboardService";

function BackendTest() {
    const [backendStatus, setBackendStatus] = useState("Checking...");
    const [cities, setCities] = useState([]);
    const [error, setError] = useState("");

    useEffect(() => {
        const loadDashboardData = async () => {
            try {
                const health = await checkBackend();
                const cityData = await getCities();

                setBackendStatus(health.status);
                setCities(cityData.cities);
            } catch (err) {
                setBackendStatus("Disconnected");
                setError(
                    err.response?.data?.detail || err.message
                );
            }
        };

        loadDashboardData();
    }, []);

    return (
        <div style={{ padding: "30px" }}>
            <h1>WeatherHub Connection Test</h1>

            <h2>
                Backend Status: {backendStatus}
            </h2>

            {error && <p style={{ color: "red" }}>{String(error)}</p>}

            <h2>Available Cities: {cities.length}</h2>

            {cities.map((city) => (
                <p key={city}>{city}</p>
            ))}
        </div>
    );
}

export default BackendTest;