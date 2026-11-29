clc; clear;

% Definir rutas
kw2asc_path = 'D:\AreaTrabajo\Acel-RegXEst\KW2ASC32.EXE';
archivo_evt = 'D:\AreaTrabajo\Acel-RegXEst\AVarioseje\2000\200009200337.evt';

% Crear una carpeta temporal en RAM (opcional: usar un disco temporal si el sistema lo permite)
temp_dir = tempname;  % Crea una carpeta temporal
mkdir(temp_dir);

% Copiar el archivo EVT a la carpeta temporal
temp_evt = fullfile(temp_dir, 'temp.evt');
copyfile(archivo_evt, temp_evt);

% Ejecutar KW2ASC32.EXE en la carpeta temporal
comando = sprintf('"%s" "%s" -H', kw2asc_path, temp_evt);
[status, cmdout] = system(comando);

% Mostrar salida del comando
disp(cmdout);

% Verificar si el archivo .HDR se generó en la carpeta temporal
temp_HDR = fullfile(temp_dir, 'temp.HDR');

if exist(temp_HDR, 'file') == 2
    % Leer el contenido del archivo HDR en memoria
    fid = fopen(temp_HDR, 'r');
    contenido_HDR = fread(fid, '*char')';
    fclose(fid);
    
    % Mostrar contenido del archivo HDR
    disp('Contenido del archivo .HDR:');
    disp(contenido_HDR);
    
    % Eliminar archivos temporales después de leerlos
    delete(fullfile(temp_dir, '*'));
    rmdir(temp_dir);
else
    error('No se generó el archivo .HDR en la carpeta temporal.');
end
