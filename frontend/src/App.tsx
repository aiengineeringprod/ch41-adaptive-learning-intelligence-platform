import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './lib/auth';
import { Layout } from './components/Layout';
import { Login } from './pages/Login';
import { Dashboard } from './pages/Dashboard';
import { Learners } from './pages/Learners';
import { WorkflowRuns } from './pages/WorkflowRuns';
import { Approvals } from './pages/Approvals';
import { Ingestion } from './pages/Ingestion';
import { Audit } from './pages/Audit';
import { Glossary } from './pages/kb/Glossary';
import { About } from './pages/kb/About';
import { Tools } from './pages/kb/Tools';
import { CodeTour } from './pages/kb/CodeTour';
import { ApiReference } from './pages/kb/ApiReference';
import { CheckUnderstanding } from './pages/kb/CheckUnderstanding';

function Shell() {
  const { session } = useAuth();
  if (!session) return <Login />;
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="learners" element={<Learners />} />
        <Route path="workflow" element={<WorkflowRuns />} />
        <Route path="approvals" element={<Approvals />} />
        <Route path="ingestion" element={<Ingestion />} />
        <Route path="audit" element={<Audit />} />
        <Route path="kb/glossary" element={<Glossary />} />
        <Route path="kb/about" element={<About />} />
        <Route path="kb/tools" element={<Tools />} />
        <Route path="kb/code" element={<CodeTour />} />
        <Route path="kb/api" element={<ApiReference />} />
        <Route path="kb/check" element={<CheckUnderstanding />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Shell />
      </BrowserRouter>
    </AuthProvider>
  );
}
