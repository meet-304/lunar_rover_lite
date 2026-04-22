const BASE_URL = 'http://localhost:8000';

export const createMission = async (startLat, startLon, goalLat, goalLon, algorithm = 'auto') => {
  const response = await fetch(`${BASE_URL}/mission/create`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      start: { lat: parseFloat(startLat), lon: parseFloat(startLon) },
      goal: { lat: parseFloat(goalLat), lon: parseFloat(goalLon) },
      algorithm: algorithm
    })
  });
  
  if (!response.ok) throw new Error('Failed to create mission');
  return response.json();
};

export const checkMissionStatus = async (missionId) => {
  const response = await fetch(`${BASE_URL}/mission/${missionId}/status`);
  if (!response.ok) throw new Error('Failed to fetch status');
  return response.json();
};

export const getMissionSummary = async (missionId) => {
  const response = await fetch(`${BASE_URL}/mission/${missionId}/summary`);
  if (!response.ok) throw new Error('Failed to fetch summary');
  return response.json();
};

export const getMissionHistory = async () => {
  const response = await fetch('http://127.0.0.1:8000/mission');
  if (!response.ok) throw new Error('Failed to fetch history');
  return response.json();
};