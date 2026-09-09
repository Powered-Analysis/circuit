import { useState, type ReactNode } from 'react'

import { useAuth } from '../auth/AuthProvider'
import { ChangePasswordForm } from './ChangePasswordForm'
import { DeleteDataSection } from './DeleteDataSection'
import { PrivacyDisclosureDialog } from './PrivacyDisclosureDialog'

interface SettingsSectionProps {
  title: string
  children: ReactNode
}

function SettingsSection({ title, children }: SettingsSectionProps) {
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-6">
      <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
      <div className="mt-3">{children}</div>
    </section>
  )
}

/** User Settings dashboard (PRD 10 § User Settings dashboard). */
export function SettingsView() {
  const { signOut } = useAuth()
  const [disclosureOpen, setDisclosureOpen] = useState(false)

  return (
    <div className="mx-auto max-w-3xl px-6 py-10">
      <h2 className="text-lg font-semibold text-slate-900">Settings</h2>

      <div className="mt-6 space-y-4">
        <SettingsSection title="Change password">
          <ChangePasswordForm />
        </SettingsSection>

        <SettingsSection title="Privacy disclosure">
          <button
            type="button"
            onClick={() => setDisclosureOpen(true)}
            className="rounded-md border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
          >
            Review privacy disclosure
          </button>
        </SettingsSection>

        <SettingsSection title="Delete my data">
          <DeleteDataSection />
        </SettingsSection>

        <SettingsSection title="Sign out">
          <button
            type="button"
            onClick={() => void signOut()}
            className="rounded-md border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
          >
            Sign out
          </button>
        </SettingsSection>
      </div>

      {disclosureOpen && <PrivacyDisclosureDialog onClose={() => setDisclosureOpen(false)} />}
    </div>
  )
}
