<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;

return new class () extends Migration {
    /**
     * Run the migrations.
     */
    public function up(): void
    {
        // Instead of trying to drop specific constraints, we'll query the system tables
        // to find and drop the existing constraints
        $this->dropSequenceConstraints();

        // Rename digital sequences
        DB::unprepared('ALTER SEQUENCE digital_catalog_page_id_seq RENAME TO digital_publication_page_id_seq');
        DB::unprepared('ALTER SEQUENCE digital_catalog_revisions_id_seq RENAME TO digital_publication_revisions_id_seq');
        DB::unprepared('ALTER SEQUENCE digital_catalog_slugs_id_seq RENAME TO digital_publication_slugs_id_seq');
        DB::unprepared('ALTER SEQUENCE digital_catalogs_id_seq RENAME TO digital_publications_id_seq');

        // Rename printed sequences
        DB::unprepared('ALTER SEQUENCE printed_catalog_revisions_id_seq RENAME TO printed_publication_revisions_id_seq');
        DB::unprepared('ALTER SEQUENCE printed_catalog_slugs_id_seq RENAME TO printed_publication_slugs_id_seq');
        DB::unprepared('ALTER SEQUENCE printed_catalogs_id_seq RENAME TO printed_publications_id_seq');

        // Update sequence defaults
        DB::unprepared('ALTER TABLE digital_publication_page ALTER COLUMN id SET DEFAULT nextval(\'digital_publication_page_id_seq\')');
        DB::unprepared('ALTER TABLE digital_publication_revisions ALTER COLUMN id SET DEFAULT nextval(\'digital_publication_revisions_id_seq\')');
        DB::unprepared('ALTER TABLE digital_publication_slugs ALTER COLUMN id SET DEFAULT nextval(\'digital_publication_slugs_id_seq\')');
        DB::unprepared('ALTER TABLE digital_publications ALTER COLUMN id SET DEFAULT nextval(\'digital_publications_id_seq\')');

        DB::unprepared('ALTER TABLE printed_publication_revisions ALTER COLUMN id SET DEFAULT nextval(\'printed_publication_revisions_id_seq\')');
        DB::unprepared('ALTER TABLE printed_publication_slugs ALTER COLUMN id SET DEFAULT nextval(\'printed_publication_slugs_id_seq\')');
        DB::unprepared('ALTER TABLE printed_publications ALTER COLUMN id SET DEFAULT nextval(\'printed_publications_id_seq\')');
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        // Drop existing sequence defaults
        $this->dropSequenceConstraints();

        // Rename digital sequences back
        DB::unprepared('ALTER SEQUENCE digital_publication_page_id_seq RENAME TO digital_catalog_page_id_seq');
        DB::unprepared('ALTER SEQUENCE digital_publication_revisions_id_seq RENAME TO digital_catalog_revisions_id_seq');
        DB::unprepared('ALTER SEQUENCE digital_publication_slugs_id_seq RENAME TO digital_catalog_slugs_id_seq');
        DB::unprepared('ALTER SEQUENCE digital_publications_id_seq RENAME TO digital_catalogs_id_seq');

        // Rename printed sequences back
        DB::unprepared('ALTER SEQUENCE printed_publication_revisions_id_seq RENAME TO printed_catalog_revisions_id_seq');
        DB::unprepared('ALTER SEQUENCE printed_publication_slugs_id_seq RENAME TO printed_catalog_slugs_id_seq');
        DB::unprepared('ALTER SEQUENCE printed_publications_id_seq RENAME TO printed_catalogs_id_seq');

        // Update sequence defaults
        DB::unprepared('ALTER TABLE digital_publication_page ALTER COLUMN id SET DEFAULT nextval(\'digital_catalog_page_id_seq\')');
        DB::unprepared('ALTER TABLE digital_publication_revisions ALTER COLUMN id SET DEFAULT nextval(\'digital_catalog_revisions_id_seq\')');
        DB::unprepared('ALTER TABLE digital_publication_slugs ALTER COLUMN id SET DEFAULT nextval(\'digital_catalog_slugs_id_seq\')');
        DB::unprepared('ALTER TABLE digital_publications ALTER COLUMN id SET DEFAULT nextval(\'digital_catalogs_id_seq\')');

        DB::unprepared('ALTER TABLE printed_publication_revisions ALTER COLUMN id SET DEFAULT nextval(\'printed_catalog_revisions_id_seq\')');
        DB::unprepared('ALTER TABLE printed_publication_slugs ALTER COLUMN id SET DEFAULT nextval(\'printed_catalog_slugs_id_seq\')');
        DB::unprepared('ALTER TABLE printed_publications ALTER COLUMN id SET DEFAULT nextval(\'printed_catalogs_id_seq\')');
    }

    /**
     * Drop sequence constraints for all relevant tables
     */
    private function dropSequenceConstraints(): void
    {
        // Baseline local adaptation for PostgreSQL 18: pg_constraint exposes
        // NOT NULL constraints as type 'n'; dropping those fails while the
        // column is in a primary key. Dropping the sequence default is all the
        // rename step actually requires.
        $tables = [
            'digital_publication_page',
            'digital_publication_revisions',
            'digital_publication_slugs',
            'digital_publications',
            'printed_publication_revisions',
            'printed_publication_slugs',
            'printed_publications'
        ];
        foreach ($tables as $table) {
            DB::statement("ALTER TABLE {$table} ALTER COLUMN id DROP DEFAULT");
        }
    }
};
