/**
 * Papi Hermes Orchestrator — Zod schemas.
 * Espelha 1:1 os models Pydantic do orchestrator (app/models.py).
 * Fonte da verdade: /openapi.json do orchestrator.
 */
import { z } from "zod";

// ==================== Enums ====================
export const PlanSchema = z.enum(["free", "pro", "business"]);
export type Plan = z.infer<typeof PlanSchema>;

export const InstanceStatusSchema = z.enum([
  "provisioning",
  "active",
  "suspended",
  "deleted",
]);
export type InstanceStatus = z.infer<typeof InstanceStatusSchema>;

export const ChannelTypeSchema = z.enum([
  "telegram",
  "whatsapp",
  "discord",
  "slack",
]);
export type ChannelType = z.infer<typeof ChannelTypeSchema>;

// ==================== Requests ====================
export const CreateInstanceRequestSchema = z.object({
  tenant_id: z.string().min(1).max(64),
  plan: PlanSchema,
  display_name: z.string().optional(),
});
export type CreateInstanceRequest = z.infer<typeof CreateInstanceRequestSchema>;

export const UpdateInstanceRequestSchema = z.object({
  plan: PlanSchema.optional(),
  display_name: z.string().optional(),
  model: z.string().optional(),
});
export type UpdateInstanceRequest = z.infer<typeof UpdateInstanceRequestSchema>;

export const ConnectChannelRequestSchema = z.object({
  channel: ChannelTypeSchema,
  credentials: z.record(z.string(), z.any()),
});
export type ConnectChannelRequest = z.infer<typeof ConnectChannelRequestSchema>;

// ==================== Responses ====================
export const InstanceResponseSchema = z.object({
  instance_id: z.string(),
  tenant_id: z.string(),
  container_name: z.string(),
  port: z.number(),
  api_url: z.string(),
  api_key: z.string(),
  plan: PlanSchema,
  status: InstanceStatusSchema,
  model: z.string().nullable().optional(),
  created_at: z.string(),
  omniroute_key_id: z.string(),
  dashboard_url: z.string(),
  dashboard_user: z.string(),
  dashboard_password: z.string(),
});
export type InstanceResponse = z.infer<typeof InstanceResponseSchema>;

export const ListInstancesResponseSchema = z.object({
  instances: z.array(InstanceResponseSchema),
});
export type ListInstancesResponse = z.infer<typeof ListInstancesResponseSchema>;

export const UsageResponseSchema = z.object({
  instance_id: z.string(),
  plan: PlanSchema,
  period_start: z.string(),
  period_end: z.string(),
  tokens_in: z.number(),
  tokens_out: z.number(),
  cost_usd: z.number(),
  request_count: z.number(),
});
export type UsageResponse = z.infer<typeof UsageResponseSchema>;

export const HealthResponseSchema = z.object({
  status: z.string(),
  orchestrator: z.string(),
  docker_ok: z.boolean(),
  omniroute_ok: z.boolean(),
  instances_count: z.number(),
});
export type HealthResponse = z.infer<typeof HealthResponseSchema>;
