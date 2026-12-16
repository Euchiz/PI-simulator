import { sqliteTable, integer, text, index } from 'drizzle-orm/sqlite-core';
export const supplyEvent = sqliteTable('supply_event', {
  rev: integer('rev').primaryKey({autoIncrement:true}),
  operation: text('operation').notNull().unique(),
  itemId: text('item_id').notNull(),
  actor: text('actor').notNull(),
  at: text('at').notNull(),
  action: text('action').notNull(),
  request: text('request').notNull(),
  record: text('record').notNull()
}, t=>[index('supply_item_revision').on(t.itemId,t.rev)]);

export const decisionRequest = sqliteTable('decision_request', {
  id: text('id').primaryKey(),
  agent: text('agent').notNull(),
  requestedAt: text('requested_at').notNull(),
  question: text('question').notNull(),
  clearedAt: text('cleared_at')
}, t=>[index('decision_pending').on(t.clearedAt,t.requestedAt)]);
