import { Check, Minus } from 'lucide-react'

import { ROLE_MATRIX } from '@/features/org/labels'

import { ROLES } from '../../api/schemas'
import { ROLE_LABELS } from '../../format'
import { DataTable } from '../../ui/list'

function Access({ scope }: { readonly scope: string | null }) {
  if (scope === null) {
    return (
      <span className="text-muted-foreground">
        <Minus aria-hidden="true" className="size-4" />
        <span className="sr-only">No</span>
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1.5">
      <Check aria-hidden="true" className="size-4 shrink-0 text-emerald-700" />
      {scope}
    </span>
  )
}

/** What each role may do. For information: roles are fixed and the API enforces them. */
export function RolesSection() {
  return (
    <>
      <p className="mb-4 max-w-2xl text-sm text-muted-foreground">
        Every member has one of four fixed roles. The server checks them on every request; the
        application only hides what a role cannot do. Custom roles are not part of the product.
      </p>
      <DataTable
        label="Roles and permissions"
        rows={ROLE_MATRIX}
        columns={[
          {
            key: 'action',
            header: 'Action',
            cell: (r) => <span className="font-medium">{r.action}</span>,
          },
          ...ROLES.map((role) => ({
            key: role,
            header: ROLE_LABELS[role],
            cell: (r: (typeof ROLE_MATRIX)[number]) => <Access scope={r.by[role]} />,
          })),
        ]}
      />
    </>
  )
}
