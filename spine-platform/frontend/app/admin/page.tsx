"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { api, ApiError } from "@/lib/api-client";
import { useIdentity } from "@/providers/identity-provider";

type Member = {
  user_id: string;
  email: string;
  name: string;
  is_active: boolean;
  primary_role: string;
  roles: string[];
};

type MembersResponse = { items: Member[] };

const TENANT_ROLE_OPTIONS = ["CREATOR", "SME_REVIEWER", "VIEWER"] as const;
const ADMIN_ROLE = "ADMIN";
const LABELS: Record<string, string> = {
  ADMIN: "Tenant Administrator",
  CREATOR: "Creator",
  SME_REVIEWER: "SME Reviewer",
  VIEWER: "Viewer",
};

function message(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error) return err.message;
  return "Something went wrong.";
}

/** Tenant and super administrators manage members, roles and access in the current tenant. */
export default function AdministrationPage() {
  const { roles, isLoading } = useIdentity();
  const isSuper = roles.includes("SUPER_ADMIN");
  const canAdminister = isSuper || roles.includes(ADMIN_ROLE);
  const grantable = isSuper
    ? [ADMIN_ROLE, ...TENANT_ROLE_OPTIONS]
    : [...TENANT_ROLE_OPTIONS];

  return (
    <AppShell>
      <PageHeader
        title="Administration"
        subtitle={
          isSuper
            ? "Super Administrator: manage members and roles in this tenant. You can sign in to any tenant."
            : "Tenant Administrator: manage members, roles and access in this tenant."
        }
      />
      {isLoading ? (
        <p role="status">Loading...</p>
      ) : !canAdminister ? (
        <p role="alert" className="text-sm text-muted-foreground">
          Administration requires the Tenant Administrator or Super
          Administrator role.
        </p>
      ) : (
        <div className="space-y-6">
          <AddMemberForm grantable={grantable} />
          <MemberList isSuper={isSuper} grantable={grantable} />
        </div>
      )}
    </AppShell>
  );
}

function AddMemberForm({ grantable }: { grantable: string[] }) {
  const queryClient = useQueryClient();
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [roles, setRoles] = useState<string[]>(["VIEWER"]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await api.post("/api/v1/admin/users", { email, name, password, roles });
      setEmail("");
      setName("");
      setPassword("");
      setRoles(["VIEWER"]);
      await queryClient.invalidateQueries({ queryKey: ["admin-members"] });
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardContent className="py-4">
        <form onSubmit={submit} className="space-y-3" aria-label="Add member">
          <h2 className="font-medium">Add a member</h2>
          <div className="grid gap-3 md:grid-cols-3">
            <label className="text-sm">
              Email
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="mt-1 w-full rounded border px-2 py-1"
              />
            </label>
            <label className="text-sm">
              Name
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="mt-1 w-full rounded border px-2 py-1"
              />
            </label>
            <label className="text-sm">
              Initial password (10+ characters)
              <input
                type="password"
                required
                minLength={10}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="mt-1 w-full rounded border px-2 py-1"
              />
            </label>
          </div>
          <RoleChecks
            grantable={grantable}
            selected={roles}
            onChange={setRoles}
            idPrefix="new"
          />
          {error && (
            <p role="alert" className="text-sm text-red-700">
              {error}
            </p>
          )}
          <Button type="submit" disabled={busy || roles.length === 0}>
            {busy ? "Adding..." : "Add member"}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}

function RoleChecks({
  grantable,
  selected,
  onChange,
  idPrefix,
  disabled = false,
}: {
  grantable: string[];
  selected: string[];
  onChange: (roles: string[]) => void;
  idPrefix: string;
  disabled?: boolean;
}) {
  return (
    <fieldset className="flex flex-wrap gap-4" disabled={disabled}>
      <legend className="sr-only">Roles</legend>
      {grantable.map((role) => (
        <label key={role} className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            id={`${idPrefix}-${role}`}
            checked={selected.includes(role)}
            onChange={(e) =>
              onChange(
                e.target.checked
                  ? [...selected, role]
                  : selected.filter((r) => r !== role),
              )
            }
          />
          {LABELS[role] ?? role}
        </label>
      ))}
    </fieldset>
  );
}

function MemberList({
  isSuper,
  grantable,
}: {
  isSuper: boolean;
  grantable: string[];
}) {
  const queryClient = useQueryClient();
  const members = useQuery({
    queryKey: ["admin-members"],
    queryFn: () => api.get<MembersResponse>("/api/v1/admin/users"),
  });
  const [notice, setNotice] = useState<string | null>(null);

  async function run(action: () => Promise<unknown>, done: string) {
    setNotice(null);
    try {
      await action();
      setNotice(done);
      await queryClient.invalidateQueries({ queryKey: ["admin-members"] });
    } catch (err) {
      setNotice(message(err));
    }
  }

  if (members.isPending) return <p role="status">Loading members...</p>;
  if (members.isError) {
    return (
      <p role="alert" className="text-sm text-red-700">
        {message(members.error)}
      </p>
    );
  }

  return (
    <section aria-label="Members" className="space-y-3">
      {notice && (
        <p role="status" className="text-sm">
          {notice}
        </p>
      )}
      {members.data.items.map((member) => (
        <MemberRow
          key={member.user_id}
          member={member}
          isSuper={isSuper}
          grantable={grantable}
          onRoles={(roles) =>
            run(
              () =>
                api.put(`/api/v1/admin/users/${member.user_id}/roles`, {
                  roles,
                }),
              `Roles updated for ${member.email}.`,
            )
          }
          onActive={(active) =>
            run(
              () =>
                api.post(`/api/v1/admin/users/${member.user_id}/active`, {
                  active,
                }),
              `${member.email} ${active ? "enabled" : "disabled"}.`,
            )
          }
          onPassword={(password) =>
            run(
              () =>
                api.post(`/api/v1/admin/users/${member.user_id}/password`, {
                  password,
                }),
              `Password reset for ${member.email}.`,
            )
          }
        />
      ))}
    </section>
  );
}

function MemberRow({
  member,
  isSuper,
  grantable,
  onRoles,
  onActive,
  onPassword,
}: {
  member: Member;
  isSuper: boolean;
  grantable: string[];
  onRoles: (roles: string[]) => void;
  onActive: (active: boolean) => void;
  onPassword: (password: string) => void;
}) {
  const [draft, setDraft] = useState<string[]>(member.roles);
  const [password, setPassword] = useState("");
  const targetIsAdmin = member.roles.includes(ADMIN_ROLE);
  // The server enforces this too; the UI only avoids offering changes that would be refused.
  const locked = targetIsAdmin && !isSuper;

  return (
    <Card data-testid={`member-${member.user_id}`}>
      <CardContent className="py-4 space-y-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <p className="font-medium">{member.name}</p>
            <p className="text-xs text-muted-foreground">{member.email}</p>
          </div>
          <p className="text-xs">
            {member.is_active ? "Active" : "Disabled"} · Roles:{" "}
            {member.roles.map((r) => LABELS[r] ?? r).join(", ") || "none"}
          </p>
        </div>
        <RoleChecks
          grantable={
            isSuper ? grantable : grantable.filter((r) => r !== ADMIN_ROLE)
          }
          selected={draft}
          onChange={setDraft}
          idPrefix={`m-${member.user_id}`}
          disabled={locked}
        />
        {locked && (
          <p className="text-xs text-muted-foreground">
            Only a Super Administrator can change a Tenant Administrator.
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          <Button
            size="sm"
            onClick={() => onRoles(draft)}
            disabled={locked || draft.length === 0}
          >
            Save roles
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={() => onActive(!member.is_active)}
            disabled={locked}
          >
            {member.is_active ? "Disable" : "Enable"}
          </Button>
        </div>
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            onPassword(password);
            setPassword("");
          }}
        >
          <label className="text-sm">
            New password
            <input
              type="password"
              minLength={10}
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              disabled={locked}
              className="mt-1 block rounded border px-2 py-1"
            />
          </label>
          <Button type="submit" size="sm" variant="outline" disabled={locked}>
            Reset password
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
