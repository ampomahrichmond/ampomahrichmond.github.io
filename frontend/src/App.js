import React from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import { Container } from '@mui/material';
import { useAuth } from './contexts/AuthContext';

// Layout
import Layout from './components/Layout';

// Pages
import Login from './pages/Login';
import Dashboard from './pages/Dashboard';
import MySurveys from './pages/MySurveys';
import MyApprovals from './pages/MyApprovals';
import StartSurvey from './pages/StartSurvey';
import SurveyForm from './pages/SurveyForm';
import SurveyReview from './pages/SurveyReview';
import Analytics from './pages/Analytics';

// Admin pages
import AdminTemplates from './pages/admin/Templates';
import AdminPersonas from './pages/admin/Personas';
import AdminEmailTemplates from './pages/admin/EmailTemplates';
import AdminUsers from './pages/admin/Users';

// Protected route component
const ProtectedRoute = ({ children, adminOnly = false }) => {
  const { user, isAuthenticated } = useAuth();

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  if (adminOnly && user?.role !== 'admin') {
    return <Navigate to="/" replace />;
  }

  return children;
};

function App() {
  const { isAuthenticated } = useAuth();

  return (
    <Routes>
      <Route path="/login" element={
        isAuthenticated ? <Navigate to="/" replace /> : <Login />
      } />

      <Route path="/" element={
        <ProtectedRoute>
          <Layout />
        </ProtectedRoute>
      }>
        <Route index element={<Dashboard />} />
        <Route path="my-surveys" element={<MySurveys />} />
        <Route path="my-approvals" element={<MyApprovals />} />
        <Route path="start-survey" element={<StartSurvey />} />
        <Route path="surveys/:id" element={<SurveyForm />} />
        <Route path="surveys/:id/review" element={<SurveyReview />} />
        <Route path="analytics" element={<Analytics />} />

        {/* Admin routes */}
        <Route path="admin">
          <Route path="templates" element={
            <ProtectedRoute adminOnly>
              <AdminTemplates />
            </ProtectedRoute>
          } />
          <Route path="personas" element={
            <ProtectedRoute adminOnly>
              <AdminPersonas />
            </ProtectedRoute>
          } />
          <Route path="emails" element={
            <ProtectedRoute adminOnly>
              <AdminEmailTemplates />
            </ProtectedRoute>
          } />
          <Route path="users" element={
            <ProtectedRoute adminOnly>
              <AdminUsers />
            </ProtectedRoute>
          } />
        </Route>
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default App;
