export function Splash() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-[#090e18]">
      <div
        role="status"
        aria-label="Loading"
        className="h-8 w-8 animate-spin rounded-full border-2 border-cyan-300/20 border-t-cyan-300"
      />
    </div>
  );
}