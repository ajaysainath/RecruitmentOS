
"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import {
  api,
  ApiError,
  logoutSession,
  refreshAccessToken,
  setAccessToken,
  validateAccessToken,
} from "@/lib/api";

export type Membership = {
  org_id: string;
  role: string;
};

export type User = {
  id: string;
  name: string;
  email: string;
  memberships: Membership[];
};

export type RegisterInput = {
  name: string;
  email: string;
  password: string;
  organization_name: string;
  organization_type: "company" | "college";
};

type AuthStatus =
  | "loading"
  | "authenticated"
  | "anonymous";

type AuthContextValue = {
  user: User | null;
  status: AuthStatus;
  login: (
    email: string,
    password: string,
  ) => Promise<void>;
  register: (input: RegisterInput) => Promise<void>;
  logout: () => Promise<void>;
};

const AuthContext =
  createContext<AuthContextValue | null>(null);

function validateUser(data: unknown): User {
  if (typeof data !== "object" || data === null) {
    throw new ApiError(502, "Invalid user response.");
  }

  const user = data as Partial<User>;

  if (
    typeof user.id !== "string" ||
    !user.id ||
    typeof user.name !== "string" ||
    typeof user.email !== "string" ||
    !Array.isArray(user.memberships) ||
    !user.memberships.every(
      (membership) =>
        membership !== null &&
        typeof membership === "object" &&
        typeof membership.org_id === "string" &&
        typeof membership.role === "string",
    )
  ) {
    throw new ApiError(502, "Invalid user response.");
  }

  return user as User;
}

export function AuthProvider({
  children,
}: {
  children: React.ReactNode;
}) {
  const [user, setUser] = useState<User | null>(null);

  const [status, setStatus] =
    useState<AuthStatus>("loading");

  const clearSession = useCallback(() => {
    setAccessToken(null);
    setUser(null);
    setStatus("anonymous");
  }, []);

  const signIn = useCallback(
    async (response: unknown) => {
      try {
        const token = validateAccessToken(response);

        setAccessToken(token);

        const me = validateUser(
          await api<unknown>("/api/auth/me"),
        );

        setUser(me);
        setStatus("authenticated");
      } catch (error) {
        clearSession();
        throw error;
      }
    },
    [clearSession],
  );

  useEffect(() => {
    let cancelled = false;

    async function restoreSession() {
      try {
        const restored = await refreshAccessToken();

        if (cancelled) return;

        if (!restored) {
          clearSession();
          return;
        }

        const me = validateUser(
          await api<unknown>("/api/auth/me"),
        );

        if (cancelled) return;

        setUser(me);
        setStatus("authenticated");
      } catch {
        if (!cancelled) {
          clearSession();
        }
      }
    }

    void restoreSession();

    return () => {
      cancelled = true;
    };
  }, [clearSession]);

  const login = useCallback(
    async (email: string, password: string) => {
      const response = await api<unknown>(
        "/api/auth/login",
        {
          method: "POST",
          body: {
            email: email.trim(),
            password,
          },
        },
      );

      await signIn(response);
    },
    [signIn],
  );

  const register = useCallback(
    async (input: RegisterInput) => {
      const response = await api<unknown>(
        "/api/auth/register",
        {
          method: "POST",
          body: input,
        },
      );

      await signIn(response);
    },
    [signIn],
  );

  const logout = useCallback(async () => {
    try {
      await logoutSession();
    } finally {
      clearSession();
    }
  }, [clearSession]);

  const value = useMemo(
    () => ({
      user,
      status,
      login,
      register,
      logout,
    }),
    [user, status, login, register, logout],
  );

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);

  if (!ctx) {
    throw new Error(
      "useAuth must be used inside AuthProvider.",
    );
  }

  return ctx;
}
