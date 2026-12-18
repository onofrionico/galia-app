import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom'
import { AuthProvider } from './context/AuthContext'
import ProtectedRoute from './components/ProtectedRoute'
import Layout from './components/layout/Layout'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Schedules from './pages/Schedules'
import MySchedule from './pages/MySchedule'
import TimeTracking from './pages/TimeTracking'
import Sales from './pages/Sales'
import Expenses from './pages/Expenses'
import CashSessions from './pages/CashSessions'
import Invoices from './pages/Invoices'
import FiscalBilling from './pages/FiscalBilling'
import FiscalSettings from './pages/admin/FiscalSettings'
import MercadoPagoSettings from './pages/admin/MercadoPagoSettings'
import PedidosYaSettings from './pages/admin/PedidosYaSettings'
import FudoCutover from './pages/admin/FudoCutover'
import MpReconciliation from './pages/MpReconciliation'
import CashSessionDetail from './pages/CashSessionDetail'
import Reports from './pages/Reports'
import Loyalty from './pages/Loyalty'
import Vouchers from './pages/Vouchers'
import GiftCards from './pages/GiftCards'
import CenaMagnolia from './pages/CenaMagnolia'
import Employees from './pages/Employees'
import EmployeeForm from './pages/EmployeeForm'
import EmployeeDetail from './pages/EmployeeDetail'
import JobPositions from './pages/JobPositions'
import MLDashboard from './pages/MLDashboard'
import Payroll from './pages/Payroll'
import PayrollDetail from './pages/PayrollDetail'
import PayrollClaims from './pages/PayrollClaims'
import MyPayrolls from './pages/MyPayrolls'
import MyPayrollDetail from './pages/MyPayrollDetail'
import ImportTimeTracking from './pages/ImportTimeTracking'
import Profile from './pages/Profile'
import HolidaysPage from './pages/HolidaysPage'
import ExpenseCategories from './pages/ExpenseCategories'
import StoreHours from './pages/StoreHours'
import VacationPeriods from './pages/VacationPeriods'
import MyAbsenceRequests from './pages/MyAbsenceRequests'
import AbsenceRequestsAdmin from './pages/AbsenceRequestsAdmin'
import AdminTimeTracking from './pages/AdminTimeTracking'
import MyDocuments from './pages/MyDocuments'
import Menu from './pages/Menu'
import MenuInbox from './pages/MenuInbox'
import { RoleProtectedRoute } from './components/RoleProtectedRoute'
import Permissions from './pages/Permissions'
import Products from './pages/Products'
import Recipes from './pages/Recipes'
import RecipeView from './pages/RecipeView'
import RecipeEditor from './pages/RecipeEditor'
import ProductDetail from './pages/ProductDetail'
import ProductCategories from './pages/ProductCategories'
import ModifierGroups from './pages/ModifierGroups'
import Supplies from './pages/Supplies'
import Stock from './pages/Stock'
import BrandingConfig from './pages/admin/BrandingConfig'
import PosSettings from './pages/admin/PosSettings'
import Suppliers from './pages/Suppliers'
import SupplierDetail from './pages/SupplierDetail'
import PosLayout from './pos/layout/PosLayout'
import PrintPage from './pos/print/PrintPage'
import { ToastProvider } from './pos/ui/Toasts'
import PosRoute from './pos/layout/PosRoute'
import PosHome from './pos/layout/PosHome'
import SalonPage from './pos/floor/SalonPage'
import CounterPage from './pos/counter/CounterPage'
import PosConfigPage from './pos/config/PosConfigPage'
import FudoPaymentMapsPage from './pos/config/FudoPaymentMapsPage'
import CashPage from './pos/cash/CashPage'
import SalesPage from './pos/sales/SalesPage'
import CamareroLayout from './camarero/CamareroLayout'
import TablesScreen from './camarero/TablesScreen'
import SaleScreen from './camarero/SaleScreen'
import KitchenPage from './kitchen/KitchenPage'
import KitchenRoute from './kitchen/KitchenRoute'

function App() {
  return (
    <Router>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/pos/impresion" element={<ProtectedRoute><PosRoute require="pos"><ToastProvider><PrintPage /></ToastProvider></PosRoute></ProtectedRoute>} />
          <Route path="/pos" element={<ProtectedRoute><PosRoute><PosLayout /></PosRoute></ProtectedRoute>}>
            <Route index element={<PosHome />} />
            <Route path="salon/:salonId" element={<SalonPage />} />
            <Route path="mostrador" element={<PosRoute require="pos"><CounterPage /></PosRoute>} />
            <Route path="config" element={<PosRoute require="pos"><PosConfigPage /></PosRoute>} />
            <Route path="config/fudo" element={<PosRoute require="fudoMap"><FudoPaymentMapsPage /></PosRoute>} />
            <Route path="caja" element={<PosRoute require="pos"><CashPage /></PosRoute>} />
            <Route path="ventas" element={<PosRoute require="pos"><SalesPage /></PosRoute>} />
          </Route>
          <Route path="/cocina" element={<ProtectedRoute><KitchenRoute><KitchenPage /></KitchenRoute></ProtectedRoute>} />
          <Route path="/camarero" element={<ProtectedRoute><PosRoute><CamareroLayout /></PosRoute></ProtectedRoute>}>
            <Route index element={<TablesScreen />} />
            <Route path="venta/:saleId" element={<SaleScreen />} />
          </Route>
          
          <Route element={<ProtectedRoute><Layout /></ProtectedRoute>}>
            <Route path="/" element={<Navigate to="/dashboard" replace />} />
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/schedules" element={<RoleProtectedRoute moduleName="Schedules"><Schedules /></RoleProtectedRoute>} />
            <Route path="/my-schedule" element={<MySchedule />} />
            <Route path="/time-tracking" element={<TimeTracking />} />
            <Route path="/admin-time-tracking" element={<RoleProtectedRoute moduleName="Schedules"><AdminTimeTracking /></RoleProtectedRoute>} />
            <Route path="/import-time-tracking" element={<RoleProtectedRoute moduleName="Schedules"><ImportTimeTracking /></RoleProtectedRoute>} />
            <Route path="/recipes" element={<RoleProtectedRoute moduleName="Recipes"><Recipes /></RoleProtectedRoute>} />
            <Route path="/recipes/new" element={<RoleProtectedRoute moduleName="RecipesAdmin"><RecipeEditor /></RoleProtectedRoute>} />
            <Route path="/recipes/:id/edit" element={<RoleProtectedRoute moduleName="RecipesAdmin"><RecipeEditor /></RoleProtectedRoute>} />
            <Route path="/recipes/:id" element={<RoleProtectedRoute moduleName="Recipes"><RecipeView /></RoleProtectedRoute>} />
            <Route path="/sales" element={<RoleProtectedRoute moduleName="Sales"><Sales /></RoleProtectedRoute>} />
            <Route path="/expenses" element={<RoleProtectedRoute moduleName="Expenses"><Expenses /></RoleProtectedRoute>} />
            <Route path="/cash-sessions" element={<RoleProtectedRoute moduleName="POS"><CashSessions /></RoleProtectedRoute>} />
            <Route path="/fiscal/invoices" element={<RoleProtectedRoute moduleName="POS"><Invoices /></RoleProtectedRoute>} />
            <Route path="/fiscal/billing" element={<RoleProtectedRoute adminOnly><FiscalBilling /></RoleProtectedRoute>} />
            <Route path="/cash-sessions/:id" element={<RoleProtectedRoute moduleName="POS"><CashSessionDetail /></RoleProtectedRoute>} />
            <Route path="/expense-categories" element={<RoleProtectedRoute moduleName="Expenses"><ExpenseCategories /></RoleProtectedRoute>} />
            <Route path="/fidelizacion" element={<RoleProtectedRoute moduleName="Fidelizacion"><Loyalty /></RoleProtectedRoute>} />
            <Route path="/vouchers" element={<RoleProtectedRoute moduleName="Vouchers"><Vouchers /></RoleProtectedRoute>} />
            <Route path="/gift-cards" element={<RoleProtectedRoute moduleName="GiftCards"><GiftCards /></RoleProtectedRoute>} />
            <Route path="/cena-magnolia" element={<RoleProtectedRoute moduleName="Eventos"><CenaMagnolia /></RoleProtectedRoute>} />
            <Route path="/reports" element={<RoleProtectedRoute moduleName="Reports"><Reports /></RoleProtectedRoute>} />
            <Route path="/employees" element={<RoleProtectedRoute moduleName="Employees"><Employees /></RoleProtectedRoute>} />
            <Route path="/employees/new" element={<RoleProtectedRoute moduleName="Employees"><EmployeeForm /></RoleProtectedRoute>} />
            <Route path="/employees/:id" element={<RoleProtectedRoute moduleName="Employees"><EmployeeDetail /></RoleProtectedRoute>} />
            <Route path="/employees/:id/edit" element={<RoleProtectedRoute moduleName="Employees"><EmployeeForm /></RoleProtectedRoute>} />
            <Route path="/job-positions" element={<RoleProtectedRoute moduleName="Employees"><JobPositions /></RoleProtectedRoute>} />
            <Route path="/ml-dashboard" element={<RoleProtectedRoute moduleName="Reports"><MLDashboard /></RoleProtectedRoute>} />
            <Route path="/payroll" element={<RoleProtectedRoute moduleName="Payroll"><Payroll /></RoleProtectedRoute>} />
            <Route path="/payroll/:id" element={<RoleProtectedRoute moduleName="Payroll"><PayrollDetail /></RoleProtectedRoute>} />
            <Route path="/payroll-claims" element={<RoleProtectedRoute moduleName="Payroll"><PayrollClaims /></RoleProtectedRoute>} />
            <Route path="/my-payrolls" element={<MyPayrolls />} />
            <Route path="/my-payrolls/:id" element={<MyPayrollDetail />} />
            <Route path="/my-documents" element={<MyDocuments />} />
            <Route path="/my-absence-requests" element={<MyAbsenceRequests />} />
            <Route path="/absence-requests" element={<RoleProtectedRoute adminOnly><AbsenceRequestsAdmin /></RoleProtectedRoute>} />
            <Route path="/holidays" element={<RoleProtectedRoute moduleName="Schedules"><HolidaysPage /></RoleProtectedRoute>} />
            <Route path="/store-hours" element={<RoleProtectedRoute moduleName="Schedules"><StoreHours /></RoleProtectedRoute>} />
            <Route path="/vacation-periods" element={<RoleProtectedRoute moduleName="Schedules"><VacationPeriods /></RoleProtectedRoute>} />
            <Route path="/menu" element={<RoleProtectedRoute moduleName="Menu"><Menu /></RoleProtectedRoute>} />
            <Route path="/menu/inbox" element={<RoleProtectedRoute moduleName="Menu"><MenuInbox /></RoleProtectedRoute>} />
            <Route path="/suppliers" element={<RoleProtectedRoute moduleName="Suppliers"><Suppliers /></RoleProtectedRoute>} />
            <Route path="/suppliers/:id" element={<RoleProtectedRoute moduleName="Suppliers"><SupplierDetail /></RoleProtectedRoute>} />
            <Route path="/products" element={<RoleProtectedRoute moduleName="Products"><Products /></RoleProtectedRoute>} />
            <Route path="/products/:id" element={<RoleProtectedRoute moduleName="Products"><ProductDetail /></RoleProtectedRoute>} />
            <Route path="/products/modifiers" element={<RoleProtectedRoute moduleName="Products"><ModifierGroups /></RoleProtectedRoute>} />
            <Route path="/product-categories" element={<RoleProtectedRoute moduleName="Products"><ProductCategories /></RoleProtectedRoute>} />
            <Route path="/supplies" element={<RoleProtectedRoute moduleName="Stock"><Supplies /></RoleProtectedRoute>} />
            <Route path="/stock" element={<RoleProtectedRoute moduleName="Stock"><Stock /></RoleProtectedRoute>} />
            <Route path="/permissions" element={<RoleProtectedRoute adminOnly><Permissions /></RoleProtectedRoute>} />
            <Route path="/admin/branding" element={<RoleProtectedRoute adminOnly><BrandingConfig /></RoleProtectedRoute>} />
            <Route path="/admin/pos-settings" element={<RoleProtectedRoute adminOnly><PosSettings /></RoleProtectedRoute>} />
            <Route path="/admin/fiscal" element={<RoleProtectedRoute adminOnly><FiscalSettings /></RoleProtectedRoute>} />
            <Route path="/admin/mercadopago" element={<RoleProtectedRoute adminOnly><MercadoPagoSettings /></RoleProtectedRoute>} />
            <Route path="/admin/pedidosya" element={<RoleProtectedRoute adminOnly><PedidosYaSettings /></RoleProtectedRoute>} />
            <Route path="/admin/fudo-cutover" element={<RoleProtectedRoute adminOnly><FudoCutover /></RoleProtectedRoute>} />
            <Route path="/mp/reconciliation" element={<RoleProtectedRoute moduleName="Conciliar"><MpReconciliation /></RoleProtectedRoute>} />
            <Route path="/profile" element={<Profile />} />
          </Route>
        </Routes>
      </AuthProvider>
    </Router>
  )
}

export default App
