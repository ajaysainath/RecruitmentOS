
const ROLE_RANK = {
  viewer: 0,
  recruiter: 1,
  admin: 2,
  owner: 3,
} as const;

export type Role = keyof typeof ROLE_RANK;

export function isRole(
  role: unknown,
): role is Role {
  return (
    typeof role === "string" &&
    Object.prototype.hasOwnProperty.call(
      ROLE_RANK,
      role,
    )
  );
}

export function hasRole(
  role: string | undefined,
  minimum: Role,
): boolean {
  if (!isRole(role) || !isRole(minimum)) {
    return false;
  }

  return ROLE_RANK[role] >= ROLE_RANK[minimum];
}
