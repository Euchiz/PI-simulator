CREATE TABLE `supply_event` (
	`rev` integer PRIMARY KEY AUTOINCREMENT NOT NULL,
	`operation` text NOT NULL,
	`item_id` text NOT NULL,
	`actor` text NOT NULL,
	`at` text NOT NULL,
	`action` text NOT NULL,
	`request` text NOT NULL,
	`record` text NOT NULL
);
--> statement-breakpoint
CREATE UNIQUE INDEX `supply_event_operation_unique` ON `supply_event` (`operation`);--> statement-breakpoint
CREATE INDEX `supply_item_revision` ON `supply_event` (`item_id`,`rev`);