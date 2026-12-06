import { LogOut, Moon, Sparkles, Sun } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/Button";
import { Card, CardHeader, CardTitle } from "@/components/ui/Card";
import { Field, Input } from "@/components/ui/Input";
import { PageHeader } from "@/components/ui/PageHeader";
import { useAuth } from "@/context/AuthContext";
import { useTheme } from "@/context/ThemeContext";
import { useToast } from "@/context/ToastContext";
import { getErrorMessage, getFieldErrors } from "@/lib/api";
import { cn, formatDate } from "@/lib/utils";

export function SettingsPage() {
  const { user, updateProfile, logout } = useAuth();
  const { theme, setTheme } = useTheme();
  const { toast } = useToast();
  const navigate = useNavigate();

  const [firstName, setFirstName] = useState(user?.first_name ?? "");
  const [lastName, setLastName] = useState(user?.last_name ?? "");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setFirstName(user?.first_name ?? "");
    setLastName(user?.last_name ?? "");
  }, [user]);

  const handleProfileSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setErrors({});
    try {
      await updateProfile({ first_name: firstName.trim(), last_name: lastName.trim() });
      toast({ title: "Profile updated", variant: "success" });
    } catch (error) {
      setErrors(getFieldErrors(error));
      toast({ title: "Could not update profile", description: getErrorMessage(error), variant: "error" });
    } finally {
      setSaving(false);
    }
  };

  const handleLogout = async () => {
    try {
      await logout();
      navigate("/login", { replace: true });
    } catch {
      toast({ title: "Could not sign out", variant: "error" });
    }
  };

  return (
    <div className="max-w-3xl">
      <PageHeader title="Settings" description="Manage your profile and workspace appearance." />

      <div className="space-y-6">
        <Card>
          <CardHeader className="border-b border-border pb-4">
            <div>
              <CardTitle>Profile</CardTitle>
              <p className="mt-1 text-sm text-muted">Your name is shown in the sidebar and activity.</p>
            </div>
          </CardHeader>
          <form onSubmit={handleProfileSubmit} className="space-y-4 p-5">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="First name" htmlFor="first_name" error={errors.first_name}>
                <Input
                  id="first_name"
                  value={firstName}
                  onChange={(event) => setFirstName(event.target.value)}
                  maxLength={150}
                />
              </Field>
              <Field label="Last name" htmlFor="last_name" error={errors.last_name}>
                <Input
                  id="last_name"
                  value={lastName}
                  onChange={(event) => setLastName(event.target.value)}
                  maxLength={150}
                />
              </Field>
            </div>
            <Field label="Email" htmlFor="email" hint="Email is your login identifier and cannot be changed yet.">
              <Input id="email" value={user?.email ?? ""} disabled readOnly />
            </Field>
            <div className="flex justify-end">
              <Button type="submit" loading={saving}>
                Save changes
              </Button>
            </div>
          </form>
        </Card>

        <Card>
          <CardHeader className="border-b border-border pb-4">
            <div>
              <CardTitle>Appearance</CardTitle>
              <p className="mt-1 text-sm text-muted">Choose how KnowledgeOS looks on this device.</p>
            </div>
          </CardHeader>
          <div className="grid gap-3 p-5 sm:grid-cols-2">
            {[
              { value: "light" as const, label: "Light", icon: Sun },
              { value: "dark" as const, label: "Dark", icon: Moon },
            ].map((option) => (
              <button
                key={option.value}
                type="button"
                onClick={() => setTheme(option.value)}
                className={cn(
                  "flex items-center gap-3 rounded-xl border p-4 text-left transition-colors",
                  theme === option.value
                    ? "border-primary bg-primary/5"
                    : "border-border hover:bg-surface-2",
                )}
              >
                <div
                  className={cn(
                    "flex h-9 w-9 items-center justify-center rounded-lg",
                    theme === option.value ? "bg-primary/10 text-primary" : "bg-surface-2 text-muted",
                  )}
                >
                  <option.icon className="h-4 w-4" />
                </div>
                <div>
                  <p className="text-sm font-medium">{option.label}</p>
                  <p className="text-xs text-muted">
                    {option.value === "light" ? "Bright surfaces" : "Low-light surfaces"}
                  </p>
                </div>
              </button>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader className="border-b border-border pb-4">
            <div>
              <CardTitle>Account</CardTitle>
              <p className="mt-1 text-sm text-muted">
                Signed in since {user ? formatDate(user.date_joined) : "—"}.
              </p>
            </div>
          </CardHeader>
          <div className="flex flex-col gap-3 p-5 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-sm text-muted">{user?.email}</p>
            <Button variant="secondary" onClick={handleLogout}>
              <LogOut className="h-4 w-4" />
              Sign out
            </Button>
          </div>
        </Card>

        <Card className="border-dashed bg-surface/60 p-5">
          <div className="flex items-start gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <p className="text-sm font-medium">What comes next</p>
              <p className="mt-1 text-sm leading-relaxed text-muted">
                Phase 2 adds text extraction, chunking, embeddings and grounded answers with
                citations. The document statuses you see today are the contract that pipeline will
                fulfill.
              </p>
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
