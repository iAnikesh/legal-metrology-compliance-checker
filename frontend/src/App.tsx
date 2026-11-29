import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { ProtectedRoute } from './features/authentication/ProtectedRoute';
import { AppLayout } from './components/layout/AppLayout';
import { LoginPage } from './pages/Login/LoginPage';
import { DashboardPage } from './pages/Dashboard/DashboardPage';
import { ScanPage } from './pages/Scan/ScanPage';
import { ResultsPage } from './pages/Results/ResultsPage';
import { ProductsPage } from './pages/Products/ProductsPage';
import { ProductDetailPage } from './pages/Products/ProductDetailPage';
import { ReviewQueuePage } from './pages/ReviewQueue/ReviewQueuePage';
import { RulesPage } from './pages/Rules/RulesPage';
import { ReportsPage } from './pages/Reports/ReportsPage';
import { SettingsPage } from './pages/Settings/SettingsPage';

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />

          <Route element={<ProtectedRoute />}>
            <Route element={<AppLayout />}>
              <Route path="/" element={<Navigate to="/dashboard" replace />} />
              <Route path="/dashboard" element={<DashboardPage />} />

              <Route element={<ProtectedRoute allowedRoles={['ADMIN', 'INSPECTOR', 'PUBLIC']} />}>
                <Route path="/scan" element={<ScanPage />} />
              </Route>

              <Route path="/results/:scanId" element={<ResultsPage />} />
              <Route path="/products" element={<ProductsPage />} />
              <Route path="/products/:productId" element={<ProductDetailPage />} />

              <Route element={<ProtectedRoute allowedRoles={['ADMIN', 'REVIEWER']} />}>
                <Route path="/review-queue" element={<ReviewQueuePage />} />
              </Route>

              <Route element={<ProtectedRoute allowedRoles={['ADMIN']} />}>
                <Route path="/rules" element={<RulesPage />} />
              </Route>

              <Route element={<ProtectedRoute allowedRoles={['ADMIN', 'INSPECTOR', 'REVIEWER']} />}>
                <Route path="/reports" element={<ReportsPage />} />
              </Route>

              <Route path="/settings" element={<SettingsPage />} />
            </Route>
          </Route>

          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
