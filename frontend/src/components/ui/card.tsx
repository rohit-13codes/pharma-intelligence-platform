import type { ComponentProps } from "react"
import { cn } from "@/lib/utils"

// Adapted from the shadcn/ui Card component.
export function Card({ className, ...props }: ComponentProps<"section">) {
  return <section data-slot="card" className={cn("rounded-2xl border border-[#e0e8e4] bg-white shadow-sm", className)} {...props} />
}

export function CardHeader({ className, ...props }: ComponentProps<"div">) {
  return <div data-slot="card-header" className={cn("px-5 pt-5", className)} {...props} />
}

export function CardContent({ className, ...props }: ComponentProps<"div">) {
  return <div data-slot="card-content" className={cn("p-5", className)} {...props} />
}
