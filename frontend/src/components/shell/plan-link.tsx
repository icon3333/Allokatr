"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { flushPlanChanges } from "@/hooks/use-page-persistence";

export function PlanLink({ href, ...props }: React.ComponentProps<typeof Link> & { href: string }) {
  const router = useRouter();
  return <Link {...props} href={href} onNavigate={(event) => {
    const pending = flushPlanChanges();
    if (!pending) return;
    event.preventDefault();
    void pending.then((saved) => {
      if (saved) router.push(href);
    });
  }} />;
}
