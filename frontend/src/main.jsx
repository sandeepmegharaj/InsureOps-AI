import React, { lazy, Suspense, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';
const Landing = lazy(() => import('./Landing.jsx'));
const CustomerPortal = lazy(() => import('./CustomerPortal.jsx'));
const TeamPortal = lazy(() => import('./TeamPortal.jsx'));
function App() {
  const [route,setRoute] = useState(window.location.hash);
  useEffect(() => { const update=()=>setRoute(window.location.hash); window.addEventListener('hashchange',update); return ()=>window.removeEventListener('hashchange',update); },[]);
  return <Suspense fallback={<div className="app-loading" role="status"><span className="activity-pulse"/> Loading workspace</div>}>
    {route==='#customer'?<CustomerPortal/>:route==='#team'?<TeamPortal/>:<Landing/>}
  </Suspense>;
}
createRoot(document.getElementById('root')).render(<App/>);
