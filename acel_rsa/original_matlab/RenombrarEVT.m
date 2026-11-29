clc; clear;

% Directorio raíz donde buscar archivos .evt
directorioBase = 'D:\Dia\Acel-RSA';

% Archivos de registro
archivoAntes = fullfile(directorioBase, 'archivosantes.txt');
archivoDespues = fullfile(directorioBase, 'archivosdespues.txt');

% Obtener la lista de archivos EVT antes del cambio
archivosEVT = dir(fullfile(directorioBase, '**', '*.evt'));

% Guardar la estructura de archivos antes del cambio
fidAntes = fopen(archivoAntes, 'w');
for i = 1:length(archivosEVT)
    fprintf(fidAntes, '%s\n', fullfile(archivosEVT(i).folder, archivosEVT(i).name));
end
fclose(fidAntes);

% Procesar archivos EVT
for i = 1:length(archivosEVT)
    % Obtener ruta completa del archivo
    rutaCompleta = fullfile(archivosEVT(i).folder, archivosEVT(i).name);
    
    % Obtener información del archivo (fecha de creación)
    infoArchivo = dir(rutaCompleta);
    fechaCreacion = datestr(infoArchivo.datenum, 'yyyymmddHHMM00'); 
    
    % Obtener año de la fecha de creación
    anioCreacion = str2double(fechaCreacion(1:4));
    
    % Extraer nombre del archivo sin extensión
    [~, nombreArchivo, ~] = fileparts(archivosEVT(i).name);
    
    % Extraer el año de la carpeta contenedora
    partesRuta = strsplit(archivosEVT(i).folder, filesep);
    anioCarpeta = str2double(partesRuta{end}); % Se asume que la última carpeta es el año
    
    % Verificar si el nombre del archivo tiene el formato correcto
    if length(nombreArchivo) == 12 && all(isstrprop(nombreArchivo, 'digit'))
        fechaDesdeNombre = [nombreArchivo, '00'];
    else
        fechaDesdeNombre = 'No válida';
    end
    
    % Si el nombre del archivo no tiene el formato correcto, renombrar con la fecha de creación
    if strcmp(fechaDesdeNombre, 'No válida') && anioCreacion ~= 1980 && anioCreacion ~= 1981 && anioCreacion == anioCarpeta
        nuevoNombreEVT = fullfile(archivosEVT(i).folder, [fechaCreacion(1:12), '.evt']);
        
        % Renombrar el archivo
        movefile(rutaCompleta, nuevoNombreEVT);
        fprintf('Renombrado: %s -> %s\n', archivosEVT(i).name, nuevoNombreEVT);
    end
end

% Obtener la lista de archivos EVT después del cambio
archivosEVT = dir(fullfile(directorioBase, '**', '*.evt'));

% Guardar la estructura de archivos d
