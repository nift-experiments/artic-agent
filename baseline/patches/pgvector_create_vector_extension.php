<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;

return new class extends Migration
{
    /**
     * Run the migrations.
     *
     * @return void
     */
    public function up()
    {
        // baseline local adaptation: pgvector server extension unavailable; embeddings are unused for public rendering
    }

    /**
     * Reverse the migrations.
     *
     * @return void
     */
    public function down()
    {
        // baseline local adaptation
    }
};
