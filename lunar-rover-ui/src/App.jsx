import React, { useState, useEffect } from 'react';
import { MapContainer, TileLayer, Polyline, ImageOverlay, CircleMarker } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import { Activity, Route, Zap, AlertTriangle, Mountain, List, Rocket, Crosshair, Play, Loader2 } from 'lucide-react';
import { createMission, checkMissionStatus, getMissionSummary, getMissionHistory } from './api_client';

const StatCard = ({ title, value, icon: Icon, unit }) => (
  <div className="bg-slate-800 p-6 rounded-xl border border-slate-700 shadow-lg flex items-center space-x-4">
    <div className="p-3 bg-blue-500/20 text-blue-400 rounded-lg">
      <Icon size={24} />
    </div>
    <div>
      <p className="text-slate-400 text-sm font-medium">{title}</p>
      <p className="text-2xl font-bold text-white">
        {value} <span className="text-sm text-slate-500">{unit}</span>
      </p>
    </div>
  </div>
);

export default function App() {
  const [missionData, setMissionData] = useState(null); 
  const [missionsList, setMissionsList] = useState([]);
  const [activeTab, setActiveTab] = useState('dashboard');
  
  const [startLat, setStartLat] = useState("-9.95");
  const [startLon, setStartLon] = useState("19.99");
  const [goalLat, setGoalLat] = useState("-9.90");
  const [goalLon, setGoalLon] = useState("20.05");
  const [selectedAlgorithm, setSelectedAlgorithm] = useState("auto");
  
  const [isLaunching, setIsLaunching] = useState(false);
  const [loadingStatus, setLoadingStatus] = useState("");
  const [progress, setProgress] = useState(0);

  // --- ROVER ANIMATION STATE ---
  const [simStep, setSimStep] = useState(0);

  // Fetch Database History on Page Load
  useEffect(() => {
    const fetchHistory = async () => {
      try {
        const historyData = await getMissionHistory();
        const formattedLogs = historyData.map(mission => ({
          id: mission.mission_id,
          status: mission.status,
          distance: "Stored in DB", 
          algorithm: mission.algorithm_used || "Unknown",
          date: mission.created_at ? mission.created_at.split('T')[0] : new Date().toISOString().split('T')[0]
        }));
        setMissionsList(formattedLogs);
      } catch (error) {
        console.error("Failed to load mission history:", error);
      }
    };
    fetchHistory();
  }, []); 

  // --- ROVER ANIMATION ENGINE ---
  useEffect(() => {
    if (missionData?.global_path_latlon && !isLaunching) {
      setSimStep(0); 
      const pathLen = missionData.global_path_latlon.length;
      const stepSize = Math.max(1, Math.floor(pathLen / 150)); 

      const interval = setInterval(() => {
        setSimStep(prev => {
          if (prev + stepSize >= pathLen - 1) {
            clearInterval(interval);
            return pathLen - 1; 
          }
          return prev + stepSize; 
        });
      }, 30); 

      return () => clearInterval(interval);
    }
  }, [missionData, isLaunching]);

  const handleLaunch = async () => {
    setIsLaunching(true);
    setMissionData(null);
    setProgress(5);
    setLoadingStatus("Mission created in DB...");
    
    try {
      const res = await createMission(startLat, startLon, goalLat, goalLon, selectedAlgorithm);
      
      setProgress(15);
      setLoadingStatus("🚀 Initiating Pathfinding...");
      
      pollStatus(res.mission_id);
    } catch (error) {
      console.error("Launch failed:", error);
      alert("Failed to connect to backend! Check if FastAPI is running.");
      setIsLaunching(false);
      setProgress(0);
      setLoadingStatus("");
    }
  };

  const pollStatus = (missionId) => {
    let simulatedProgress = 15; 

    const loadPastMission = async (missionId) => {
    setLoadingStatus("Retrieving Mission Logs...");
    setIsLaunching(true);
    setProgress(50);
    
    try {
      const summaryRes = await getMissionSummary(missionId);
      setProgress(100);
      
      setTimeout(() => {
        setMissionData(summaryRes);
        setActiveTab('dashboard'); // Jump back to the map tab!
        setIsLaunching(false);
        }, 300);
      } catch (error) {
        console.error("Failed to load past mission:", error);
        alert("Could not load mission details. It may not be fully completed yet.");
        setIsLaunching(false);
      }
    };
    const pollInterval = setInterval(async () => {
      try {
        const statusRes = await checkMissionStatus(missionId);
        
        if (statusRes.status === 'planning') {
          simulatedProgress += 1.5; 
          if (simulatedProgress > 92) simulatedProgress = 92; 

          setProgress(Math.floor(simulatedProgress));

          if (simulatedProgress < 25) {
            setLoadingStatus("Extracting AI Cost Map Patch...");
          } else if (simulatedProgress < 35) {
            setLoadingStatus("🗺️ AI Cost Map patch extracted...");
          } else if (simulatedProgress < 45) {
            setLoadingStatus("Running Pathfinding Algorithms...");
          } else if (simulatedProgress < 55) {
            setLoadingStatus("Auto-Fallback mode engaged. Attempting primary planner...");
          } else {
            setLoadingStatus("Executing Standard A* Search (This may take a few minutes)...");
          }
        } 
        else if (statusRes.status === 'completed') {
          clearInterval(pollInterval);
          setProgress(98);
          setLoadingStatus("✨ Mission calculated successfully! Downloading Telemetry...");
          
          const summaryRes = await getMissionSummary(missionId);
          setProgress(100);
          
          setTimeout(() => {
            setMissionData(summaryRes); 
            
            const newLog = {
              id: missionId,
              status: statusRes.status,
              distance: `${(summaryRes.summary?.total_distance_m / 1000).toFixed(2) || 0} km`,
              algorithm: summaryRes.summary?.algorithm_used || "Unknown",
              date: new Date().toISOString().split('T')[0]
            };
            setMissionsList(prev => [newLog, ...prev]);
            
            setIsLaunching(false);
            setLoadingStatus("");
            setProgress(0);
          }, 800);
          
        } else if (statusRes.status === 'failed') {
          clearInterval(pollInterval);
          alert(`Mission Failed: ${statusRes.error_message || "Unknown error during backend processing."}`);
          setIsLaunching(false);
          setProgress(0);
        }
      } catch (error) {
        console.error("Polling error:", error);
        clearInterval(pollInterval);
        setIsLaunching(false);
        setProgress(0);
      }
    }, 1500); 
  };

  return (
    <div className="min-h-screen bg-slate-900 text-slate-100 flex font-sans">
      
      {/* --- MISSION CONTROL SIDEBAR --- */}
      <div className="w-80 bg-slate-800 border-r border-slate-700 p-6 flex flex-col h-screen sticky top-0 overflow-y-auto">
        <h2 className="text-xl font-bold text-white mb-6 flex items-center">
          <Crosshair className="mr-2 text-blue-400" /> Mission Control
        </h2>

        <div className="space-y-4 mb-8">
          <div>
            <label className="block text-xs font-medium text-slate-400 mb-1">Start Latitude</label>
            <input type="number" value={startLat} onChange={e => setStartLat(e.target.value)} className="w-full bg-slate-900 border border-slate-700 rounded-md px-3 py-2 text-sm text-white focus:ring-blue-500 focus:border-blue-500" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-400 mb-1">Start Longitude</label>
            <input type="number" value={startLon} onChange={e => setStartLon(e.target.value)} className="w-full bg-slate-900 border border-slate-700 rounded-md px-3 py-2 text-sm text-white focus:ring-blue-500 focus:border-blue-500" />
          </div>
          <div className="pt-2 border-t border-slate-700"></div>
          <div>
            <label className="block text-xs font-medium text-slate-400 mb-1">Goal Latitude</label>
            <input type="number" value={goalLat} onChange={e => setGoalLat(e.target.value)} className="w-full bg-slate-900 border border-slate-700 rounded-md px-3 py-2 text-sm text-white focus:ring-blue-500 focus:border-blue-500" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-400 mb-1">Goal Longitude</label>
            <input type="number" value={goalLon} onChange={e => setGoalLon(e.target.value)} className="w-full bg-slate-900 border border-slate-700 rounded-md px-3 py-2 text-sm text-white focus:ring-blue-500 focus:border-blue-500" />
          </div>
        </div>

        <div className="mb-6">
          <label className="block text-sm font-medium text-slate-400 mb-2">Global Planner Algorithm</label>
          <select 
            value={selectedAlgorithm}
            onChange={(e) => setSelectedAlgorithm(e.target.value)}
            className="w-full bg-slate-900 border border-slate-700 text-white rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="auto">Auto Fallback (A* ➔ Hybrid ➔ RRT*)</option>
            <option value="astar">Standard A* (Shortest Path)</option>
            <option value="hybrid_astar">Hybrid A* (Kinematic Rover)</option>
            <option value="rrt_star">RRT* (Randomized Exploration)</option>
          </select>
        </div>

        <button 
          onClick={handleLaunch}
          disabled={isLaunching}
          className="w-full py-3 bg-blue-600 hover:bg-blue-500 disabled:bg-slate-700 text-white rounded-lg font-bold transition-colors flex justify-center items-center mt-auto"
        >
          {isLaunching ? <><Loader2 size={18} className="mr-2 animate-spin" /> Launching...</> : <><Play size={18} className="mr-2 fill-current" /> Launch Mission</>}
        </button>
      </div>

      {/* --- MAIN CONTENT AREA --- */}
      <div className="flex-1 p-8 overflow-y-auto">
        <div className="mb-8 border-b border-slate-700 pb-6 flex justify-between items-end">
          <div>
            <h1 className="text-3xl font-extrabold text-transparent bg-clip-text bg-gradient-to-r from-blue-400 to-emerald-400">
              Lunar Rover Telemetry
            </h1>
            <div className="flex space-x-4 mt-6">
              <button onClick={() => setActiveTab('dashboard')} className={`flex items-center px-5 py-2.5 rounded-lg font-medium transition-all duration-200 ${activeTab === 'dashboard' ? 'bg-blue-600 text-white shadow-lg shadow-blue-500/25' : 'bg-slate-800 text-slate-400 hover:bg-slate-700 hover:text-slate-200'}`}>
                <Rocket className="mr-2" size={18} /> Active Mission
              </button>
              <button onClick={() => setActiveTab('history')} className={`flex items-center px-5 py-2.5 rounded-lg font-medium transition-all duration-200 ${activeTab === 'history' ? 'bg-blue-600 text-white shadow-lg shadow-blue-500/25' : 'bg-slate-800 text-slate-400 hover:bg-slate-700 hover:text-slate-200'}`}>
                <List className="mr-2" size={18} /> Mission Log
              </button>
            </div>
          </div>
        </div>

        {activeTab === 'dashboard' ? (
          <div className="animate-in fade-in duration-500">
            
            {/* STATE 1: WAITING FOR BACKEND */}
            {isLaunching && !missionData && (
               <div className="flex flex-col items-center justify-center h-[600px] border-2 border-slate-700 rounded-2xl bg-slate-800/80 shadow-2xl">
                 <Rocket size={48} className="text-blue-400 mb-6 animate-pulse" />
                 <h3 className="text-2xl font-bold text-white mb-2 text-center">{loadingStatus}</h3>
                 <div className="w-full max-w-md bg-slate-900 rounded-full h-4 mt-6 mb-2 overflow-hidden border border-slate-700 shadow-inner">
                   <div className="bg-gradient-to-r from-blue-500 to-emerald-400 h-4 rounded-full transition-all duration-700 ease-out relative" style={{ width: `${progress}%` }}>
                     <div className="absolute inset-0 bg-white/20 animate-pulse"></div>
                   </div>
                 </div>
                 <p className="text-slate-400 font-mono mt-2 text-sm">System Progress: {progress}%</p>
               </div>
            )}

            {/* STATE 2: EMPTY */}
            {!isLaunching && !missionData && (
              <div className="flex flex-col items-center justify-center h-[600px] border-2 border-dashed border-slate-700 rounded-2xl bg-slate-800/50">
                <Rocket size={48} className="text-slate-600 mb-4" />
                <h3 className="text-xl font-bold text-slate-300 mb-2">System Standing By</h3>
                <p className="text-slate-500">Enter coordinates in the Mission Control panel and initiate a launch sequence.</p>
              </div>
            )}

            {/* STATE 3: MISSION COMPLETED & SIMULATING */}
            {missionData && !isLaunching && (
              <>
                <p className="text-slate-400 mb-6 font-mono text-sm bg-slate-800 inline-block px-3 py-1 rounded-md border border-slate-700 shadow-sm">
                  Mission ID: <span className="text-blue-400">{missionData.mission_id}</span> | Algorithm: <span className="text-emerald-400">{missionData.summary?.algorithm_used?.toUpperCase() || "PLANNING..."}</span>
                </p>

                <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-6 mb-8">
                  <StatCard title="Total Distance" value={(missionData.summary?.total_distance_m / 1000).toFixed(2) || 0} unit="km" icon={Route} />
                  <StatCard title="Energy Consumed" value={(missionData.summary?.total_energy / 1000).toFixed(1) || 0} unit="kJ" icon={Zap} />
                  <StatCard title="Max Slope" value={missionData.summary?.max_slope_deg?.toFixed(1) || 0} unit="°" icon={Mountain} />
                  <StatCard title="Risk Score" value={missionData.summary?.avg_risk_score?.toFixed(3) || 0} unit="" icon={AlertTriangle} />
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 h-[500px]">
                  <div className="lg:col-span-2 bg-slate-800 rounded-xl border border-slate-700 p-2 shadow-lg relative z-0 overflow-hidden">
                    <MapContainer key={missionData.mission_id} center={missionData.global_path_latlon[0]} zoom={11} scrollWheelZoom={true} style={{ height: '100%', width: '100%' }}>
                      
                      <TileLayer attribution='&copy; <a href="https://www.openplanetary.org/">OpenPlanetary</a>' url="https://cartocdn-gusc.global.ssl.fastly.net/opmbuilder/api/v1/map/named/opm-moon-basemap-v0-1/all/{z}/{x}/{y}.png" />

                      {/* AI U-NET COST MAP OVERLAY */}
                      {missionData.summary?.patch_bounds && (
                        <ImageOverlay url={`http://127.0.0.1:8000/static/patches/${missionData.mission_id}.png`} bounds={missionData.summary.patch_bounds} opacity={0.65} />
                      )}

                      {/* 1. FAINT PATH: The full planned route (Dashed) */}
                      <Polyline positions={missionData.global_path_latlon} pathOptions={{ color: '#475569', weight: 3, opacity: 0.6, dashArray: '5, 8' }} />
                      
                      {/* 2. ACTIVE PATH: The solid line drawn up to the rover's current step */}
                      <Polyline positions={missionData.global_path_latlon.slice(0, simStep + 1)} pathOptions={{ color: '#38bdf8', weight: 4, opacity: 1 }} />

                      {/* 3. ROVER ICON: Moves along the active path */}
                      {missionData.global_path_latlon[simStep] && (
                        <CircleMarker center={missionData.global_path_latlon[simStep]} radius={6} pathOptions={{ color: '#ffffff', fillColor: '#38bdf8', fillOpacity: 1, weight: 2 }} />
                      )}

                    </MapContainer>
                  </div>

                  <div className="bg-slate-800 rounded-xl border border-slate-700 p-6 shadow-lg flex flex-col justify-between">
                    <div>
                      <h2 className="text-xl font-bold text-white mb-6 flex items-center">
                        <Activity className="mr-2 text-emerald-400" /> Mineral Exposure
                      </h2>
                      <div className="space-y-6">
                        <div>
                          <div className="flex justify-between mb-1">
                            <span className="text-slate-300">Iron (Fe)</span>
                            <span className="text-emerald-400 font-mono">{missionData.summary?.iron_exposure_pct ?? 0}%</span>
                          </div>
                          <div className="w-full bg-slate-700 rounded-full h-2 shadow-inner">
                            <div className="bg-emerald-400 h-2 rounded-full" style={{ width: `${missionData.summary?.iron_exposure_pct ?? 0}%` }}></div>
                          </div>
                        </div>
                        <div>
                          <div className="flex justify-between mb-1">
                            <span className="text-slate-300">Thorium (Th)</span>
                            <span className="text-purple-400 font-mono">{missionData.summary?.thorium_exposure_pct ?? 0}%</span>
                          </div>
                          <div className="w-full bg-slate-700 rounded-full h-2 shadow-inner">
                            <div className="bg-purple-400 h-2 rounded-full" style={{ width: `${missionData.summary?.thorium_exposure_pct ?? 0}%` }}></div>
                          </div>
                        </div>
                        <div>
                          <div className="flex justify-between mb-1">
                            <span className="text-slate-300">Water Ice (H)</span>
                            <span className="text-blue-400 font-mono">{missionData.summary?.hydrogen_exposure_pct ?? 0}%</span>
                          </div>
                          <div className="w-full bg-slate-700 rounded-full h-2 shadow-inner">
                            <div className="bg-blue-400 h-2 rounded-full" style={{ width: `${missionData.summary?.hydrogen_exposure_pct ?? 0}%` }}></div>
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              </>
            )}
          </div>
        ) : (
          <div className="animate-in fade-in duration-500 bg-slate-800 rounded-xl border border-slate-700 shadow-lg overflow-hidden">
            <div className="p-6 border-b border-slate-700">
              <h2 className="text-xl font-bold text-white flex items-center"><List className="mr-2 text-blue-400" /> Mission Logs</h2>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm text-slate-300">
                <thead className="bg-slate-900/50 text-slate-400 font-medium uppercase text-xs">
                  <tr><th className="px-6 py-4">Mission ID</th><th className="px-6 py-4">Date</th><th className="px-6 py-4">Algorithm</th><th className="px-6 py-4">Distance</th><th className="px-6 py-4">Status</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-700">
                  {missionsList.length === 0 ? (
                    <tr><td colSpan="5" className="px-6 py-8 text-center text-slate-500">No missions recorded yet.</td></tr>
                  ) : (
                    missionsList.map((mission) => (
                      <tr key={mission.id} onClick={() => loadPastMission(mission.id)}className="hover:bg-slate-700/50 transition-colors cursor-pointer">
                        <td className="px-6 py-4 font-mono text-xs text-blue-400">{mission.id}</td>
                        <td className="px-6 py-4">{mission.date}</td>
                        <td className="px-6 py-4 font-mono text-xs">{mission.algorithm?.toUpperCase() || 'UNKNOWN'}</td>
                        <td className="px-6 py-4">{mission.distance}</td>
                        <td className="px-6 py-4">
                          <span className={`px-3 py-1 rounded-full text-xs font-medium border ${mission.status === 'completed' ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20' : mission.status === 'failed' ? 'bg-red-500/10 text-red-400 border-red-500/20' : 'bg-amber-500/10 text-amber-400 border-amber-500/20'}`}>
                            {mission.status?.toUpperCase() || 'PENDING'}
                          </span>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}