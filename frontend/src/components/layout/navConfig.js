// Definición del menú lateral: grupos por tarea, ordenados por frecuencia de uso.
// Spec: docs/superpowers/specs/2026-12-04-sidebar-reorden-design.md
import {
  LayoutDashboard,
  MonitorCheck,
  User,
  Calendar,
  LogIn,
  CalendarX,
  Wallet,
  FolderOpen,
  ShoppingBag,
  Store,
  Smartphone,
  ShoppingCart,
  Banknote,
  FileText,
  Scale,
  Landmark,
  Receipt,
  Truck,
  UsersRound,
  CalendarDays,
  Clock,
  Upload,
  CalendarClock,
  Users,
  Coins,
  AlertTriangle,
  CookingPot,
  UtensilsCrossed,
  SlidersHorizontal,
  Tags,
  ChefHat,
  Wheat,
  Boxes,
  HeartHandshake,
  BookOpen,
  Inbox,
  Coffee,
  Ticket,
  Gift,
  PartyPopper,
  LineChart,
  BarChart3,
  TrendingUp,
  Settings,
  Shield,
  Image as ImageIcon,
  Clock4,
  Palmtree,
  Flag,
  Briefcase,
  Tag,
  Printer,
  FileCheck,
  CreditCard,
  Power,
  Bike,
} from 'lucide-react'

export const homeItem = { to: '/dashboard', icon: LayoutDashboard, label: 'Inicio' }
export const profileItem = { to: '/profile', icon: User, label: 'Mi perfil' }

export const employeeItems = [
  { to: '/my-schedule', icon: Calendar, label: 'Mi grilla', module: 'MySchedule' },
  { to: '/time-tracking', icon: LogIn, label: 'Fichar', module: 'MySchedule' },
  { to: '/my-absence-requests', icon: CalendarX, label: 'Mis ausencias', module: 'MySchedule' },
  { to: '/my-payrolls', icon: Wallet, label: 'Mis sueldos', module: 'MyPayroll' },
  { to: '/my-documents', icon: FolderOpen, label: 'Mis documentos', module: 'MyPayroll' },
]

export const DEFAULT_GROUP = 'ventas'

export const navGroups = [
  {
    id: 'ventas',
    label: 'Ventas y caja',
    icon: ShoppingBag,
    accentText: 'text-galia-lime',
    accentBorder: 'border-galia-lime',
    items: [
      { to: '/pos', icon: Store, label: 'Abrir POS', anyModule: ['POS', 'Camarero'] },
      { to: '/camarero', icon: Smartphone, label: 'Camarero', anyModule: ['POS', 'Camarero'] },
      { to: '/cocina', icon: MonitorCheck, label: 'Pantalla de cocina', module: 'Cocina' },
      { to: '/sales', icon: ShoppingCart, label: 'Ventas', module: 'Sales' },
      { to: '/cash-sessions', icon: Banknote, label: 'Cajas y arqueos', module: 'POS' },
      { to: '/fiscal/invoices', icon: FileText, label: 'Comprobantes', module: 'POS' },
      { to: '/mp/reconciliation', icon: Scale, label: 'Conciliación Mercado Pago', module: 'Conciliar' },
    ],
  },
  {
    id: 'gastos',
    label: 'Gastos y proveedores',
    icon: Landmark,
    accentText: 'text-rose-200',
    accentBorder: 'border-rose-200',
    items: [
      { to: '/expenses', icon: Receipt, label: 'Gastos', module: 'Expenses' },
      { to: '/suppliers', icon: Truck, label: 'Proveedores', module: 'Suppliers' },
    ],
  },
  {
    id: 'equipo',
    label: 'Equipo',
    icon: UsersRound,
    accentText: 'text-galia-coral',
    accentBorder: 'border-galia-coral',
    items: [
      { to: '/schedules', icon: CalendarDays, label: 'Grilla de horarios', module: 'Schedules' },
      { to: '/admin-time-tracking', icon: Clock, label: 'Fichajes', module: 'Schedules' },
      { to: '/import-time-tracking', icon: Upload, label: 'Importar fichajes', subItem: true, module: 'Schedules' },
      { to: '/absence-requests', icon: CalendarClock, label: 'Solicitudes de ausencia', adminOnly: true },
      { to: '/employees', icon: Users, label: 'Empleados', module: 'Employees' },
      { to: '/vacation-periods', icon: Palmtree, label: 'Vacaciones de empleados', module: 'Schedules' },
      { to: '/payroll', icon: Coins, label: 'Sueldos', module: 'Payroll' },
      { to: '/payroll-claims', icon: AlertTriangle, label: 'Reclamos de sueldos', subItem: true, module: 'Payroll' },
    ],
  },
  {
    id: 'cocina',
    label: 'Cocina y productos',
    icon: CookingPot,
    accentText: 'text-amber-200',
    accentBorder: 'border-amber-200',
    items: [
      { to: '/products', icon: UtensilsCrossed, label: 'Productos', module: 'Products', end: true },
      { to: '/products/modifiers', icon: SlidersHorizontal, label: 'Modificadores', subItem: true, module: 'Products' },
      { to: '/product-categories', icon: Tags, label: 'Categorías', subItem: true, module: 'Products' },
      { to: '/recipes', icon: ChefHat, label: 'Recetas', module: 'Recipes' },
      { to: '/supplies', icon: Wheat, label: 'Insumos', module: 'Stock' },
      { to: '/stock', icon: Boxes, label: 'Stock', module: 'Stock' },
    ],
  },
  {
    id: 'clientes',
    label: 'Clientes y promociones',
    icon: HeartHandshake,
    accentText: 'text-blue-200',
    accentBorder: 'border-blue-200',
    items: [
      { to: '/menu', icon: BookOpen, label: 'Carta digital', module: 'Menu', end: true },
      { to: '/menu/inbox', icon: Inbox, label: 'Novedades de la carta', subItem: true, module: 'Menu' },
      { to: '/fidelizacion', icon: Coffee, label: 'Cafecitos', module: 'Fidelizacion' },
      { to: '/vouchers', icon: Ticket, label: 'Vouchers', module: 'Vouchers' },
      { to: '/gift-cards', icon: Gift, label: 'Gift cards', module: 'GiftCards' },
      { to: '/cena-magnolia', icon: PartyPopper, label: 'Eventos', module: 'Eventos' },
    ],
  },
  {
    id: 'reportes',
    label: 'Reportes',
    icon: LineChart,
    accentText: 'text-galia-cream',
    accentBorder: 'border-galia-cream',
    items: [
      { to: '/reports', icon: BarChart3, label: 'Reportes', module: 'Reports' },
      { to: '/ml-dashboard', icon: TrendingUp, label: 'Pronósticos', module: 'Reports' },
    ],
  },
  {
    id: 'config',
    label: 'Configuración',
    icon: Settings,
    accentText: 'text-gray-300',
    accentBorder: 'border-gray-300',
    items: [
      { to: '/permissions', icon: Shield, label: 'Permisos', adminOnly: true },
      { to: '/admin/branding', icon: ImageIcon, label: 'Marca', adminOnly: true },
      { to: '/store-hours', icon: Clock4, label: 'Horario del local', module: 'Schedules' },
      { to: '/holidays', icon: Flag, label: 'Feriados', module: 'Schedules' },
      { to: '/job-positions', icon: Briefcase, label: 'Puestos y tarifas', module: 'Employees' },
      { to: '/expense-categories', icon: Tag, label: 'Categorías de gastos', module: 'Expenses' },
      { to: '/admin/pos-settings', icon: Printer, label: 'POS e impresión', adminOnly: true },
      { to: '/admin/fiscal', icon: FileCheck, label: 'Facturación ARCA', adminOnly: true },
      { to: '/admin/mercadopago', icon: CreditCard, label: 'Mercado Pago', adminOnly: true },
      { to: '/admin/pedidosya', icon: Bike, label: 'PedidosYa', adminOnly: true },
      { to: '/admin/fudo-cutover', icon: Power, label: 'Corte con Fudo', adminOnly: true },
    ],
  },
]

export const filterItems = (items, canSee) => items.filter(canSee)

export const filterGroups = (groups, canSee) =>
  groups
    .map(group => ({ ...group, items: filterItems(group.items, canSee) }))
    .filter(group => group.items.length > 0)

export const matchesPath = (pathname, to) => pathname === to || pathname.startsWith(`${to}/`)

export const getActiveGroup = (pathname, groups = navGroups) => {
  let best = null
  for (const group of groups) {
    for (const item of group.items) {
      if (matchesPath(pathname, item.to) && (!best || item.to.length > best.length)) {
        best = { id: group.id, length: item.to.length }
      }
    }
  }
  return best?.id ?? null
}

export const getInitialGroup = (pathname, stored, visible) => {
  const fromRoute = getActiveGroup(pathname, visible)
  if (fromRoute) return fromRoute
  const ids = visible.map(g => g.id)
  if (stored && ids.includes(stored)) return stored
  if (ids.includes(DEFAULT_GROUP)) return DEFAULT_GROUP
  return null
}
