import React from 'react';
import { Card, CardContent } from '@/components/ui/card';
import { LucideIcon } from 'lucide-react';

interface StatCardProps {
  title: string;
  value: string | number;
  subtitle?: string;
  icon: LucideIcon;
  trend?: string;
}

export function StatCard({ title, value, subtitle, icon: Icon, trend }: StatCardProps) {
  return (
    <Card className="hover:border-zinc-700/80 transition-all">
      <CardContent className="p-6">
        <div className="flex items-center justify-between">
          <p className="text-xs font-medium uppercase tracking-wider text-zinc-400">{title}</p>
          <div className="p-2 rounded-lg bg-zinc-800/60 border border-zinc-700/40 text-blue-400">
            <Icon className="w-5 h-5" />
          </div>
        </div>
        <div className="mt-4 flex items-baseline gap-2">
          <span className="text-3xl font-bold tracking-tight text-white">{value}</span>
          {trend && <span className="text-xs font-medium text-emerald-400">{trend}</span>}
        </div>
        {subtitle && <p className="mt-1 text-xs text-zinc-500">{subtitle}</p>}
      </CardContent>
    </Card>
  );
}
