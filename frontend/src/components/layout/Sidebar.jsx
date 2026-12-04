import { useState, useEffect } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { useAuth } from '@/context/AuthContext'
import { ChevronDown, X } from 'lucide-react'
import {
  homeItem,
  profileItem,
  employeeItems,
  navGroups,
  filterItems,
  filterGroups,
  getActiveGroup,
  getInitialGroup,
} from './navConfig'

const STORAGE_KEY = 'sidebar_open_group'

const ActiveFlower = () => (
  <img src="/brand/flower-lime.png" alt="" aria-hidden="true" className="h-3.5 w-3.5 flex-shrink-0" />
)

const Sidebar = ({ isOpen, onClose }) => {
  const { isAdmin, hasModuleAccess } = useAuth()
  const location = useLocation()

  const canSee = (item) => {
    if (item.adminOnly) return isAdmin()
    if (item.anyModule) return item.anyModule.some(hasModuleAccess)
    if (!item.module) return true
    return hasModuleAccess(item.module)
  }

  const personalItems = isAdmin() ? [] : filterItems(employeeItems, canSee)
  const visibleGroups = filterGroups(navGroups, canSee)

  const [openGroup, setOpenGroup] = useState(() =>
    getInitialGroup(location.pathname, localStorage.getItem(STORAGE_KEY), visibleGroups)
  )

  useEffect(() => {
    const fromRoute = getActiveGroup(location.pathname)
    if (fromRoute) {
      setOpenGroup(fromRoute)
      localStorage.setItem(STORAGE_KEY, fromRoute)
    }
  }, [location.pathname])

  const handleGroupClick = (groupId) => {
    const next = openGroup === groupId ? null : groupId
    setOpenGroup(next)
    if (next) {
      localStorage.setItem(STORAGE_KEY, next)
    } else {
      localStorage.removeItem(STORAGE_KEY)
    }
  }

  const activeGroup = getActiveGroup(location.pathname)

  const renderNavLink = (item) => {
    const Icon = item.icon
    return (
      <NavLink
        key={item.to}
        to={item.to}
        end={item.end}
        onClick={onClose}
        className={({ isActive }) =>
          `flex items-center gap-3 px-4 py-2.5 rounded-lg transition-colors ${
            isActive
              ? 'bg-white/10 text-white'
              : 'text-galia-cream/70 hover:bg-white/5 hover:text-galia-cream'
          }`
        }
      >
        {({ isActive }) => (
          <>
            <Icon className="h-4 w-4 flex-shrink-0" />
            <span className="font-medium flex-1">{item.label}</span>
            {isActive && <ActiveFlower />}
          </>
        )}
      </NavLink>
    )
  }

  return (
    <>
      <aside className={`fixed md:static top-0 left-0 z-[60] w-64 bg-galia-plum-dark text-galia-cream border-r border-white/10 min-h-screen max-md:h-screen max-md:overflow-y-auto transition-transform duration-300 transform ${
        isOpen ? 'translate-x-0' : '-translate-x-full md:translate-x-0'
      }`}>
        <nav className="p-4 pt-[calc(1rem+env(safe-area-inset-top))] pl-[calc(1rem+env(safe-area-inset-left))] space-y-1">
          <button
            onClick={onClose}
            aria-label="Cerrar menú"
            className="md:hidden absolute top-[calc(1rem+env(safe-area-inset-top))] right-4 p-2 hover:bg-white/10 rounded-lg transition-colors"
          >
            <X className="h-6 w-6 text-galia-cream" />
          </button>

          <div className="flex justify-center pb-4 mb-2 border-b border-white/10">
            <div className="bg-galia-cream rounded-2xl p-2">
              <img src="/brand/logo.png" alt="Galia Café" className="h-14 w-auto" />
            </div>
          </div>

          {renderNavLink(homeItem)}
          {personalItems.map(item => renderNavLink(item))}

          {visibleGroups.length > 0 && (
            <div className="pt-2 space-y-1">
              {visibleGroups.map(group => {
                const GroupIcon = group.icon
                const isGroupOpen = openGroup === group.id
                const isGroupActive = activeGroup === group.id

                return (
                  <div
                    key={group.id}
                    className={`rounded-lg border-l-2 overflow-hidden transition-colors ${
                      isGroupActive ? group.accentBorder : 'border-transparent'
                    }`}
                  >
                    <button
                      onClick={() => handleGroupClick(group.id)}
                      aria-expanded={isGroupOpen}
                      className={`w-full flex items-center justify-between gap-2 px-4 py-2.5 text-sm text-left leading-snug font-semibold transition-colors ${
                        isGroupActive ? 'text-galia-cream bg-white/5' : 'text-galia-cream/70 hover:bg-white/5'
                      }`}
                    >
                      <span className="flex items-center gap-3">
                        <GroupIcon className={`h-4 w-4 flex-shrink-0 ${group.accentText}`} />
                        {group.label}
                      </span>
                      <ChevronDown
                        className={`h-4 w-4 flex-shrink-0 transition-transform duration-200 ${
                          isGroupOpen ? 'rotate-180' : ''
                        }`}
                      />
                    </button>

                    {/* Se despliega con su alto real (grid 0fr → 1fr): un tope fijo cortaba los últimos ítems de los grupos largos. */}
                    <div
                      className={`grid transition-[grid-template-rows] duration-200 ease-in-out ${
                        isGroupOpen ? 'grid-rows-[1fr]' : 'grid-rows-[0fr]'
                      }`}
                    >
                      <div className="min-h-0 overflow-hidden">
                      <div className="pb-2 pt-1 px-2 space-y-0.5">
                        {group.items.map(item => {
                          const Icon = item.icon
                          return (
                            <NavLink
                              key={item.to}
                              to={item.to}
                              end={item.end}
                              onClick={onClose}
                              className={({ isActive }) =>
                                `flex items-center gap-3 rounded-md transition-colors ${
                                  item.subItem
                                    ? 'pl-7 pr-3 py-2 text-xs'
                                    : 'px-3 py-2 text-sm'
                                } ${
                                  isActive
                                    ? 'bg-white/10 text-white font-medium'
                                    : 'text-galia-cream/70 hover:bg-white/5 hover:text-galia-cream'
                                }`
                              }
                            >
                              {({ isActive }) => (
                                <>
                                  <Icon className="h-3.5 w-3.5 flex-shrink-0" />
                                  <span className={`flex-1 ${item.subItem ? '' : 'font-medium'}`}>
                                    {item.label}
                                  </span>
                                  {isActive && <ActiveFlower />}
                                </>
                              )}
                            </NavLink>
                          )
                        })}
                      </div>
                      </div>
                    </div>
                  </div>
                )
              })}
            </div>
          )}

          <div className="border-t border-white/10 mt-2 pt-2">
            {renderNavLink(profileItem)}
          </div>
        </nav>
      </aside>

      {isOpen && (
        <div
          className="fixed inset-0 bg-black bg-opacity-50 z-[55] md:hidden"
          onClick={onClose}
        />
      )}
    </>
  )
}

export default Sidebar
